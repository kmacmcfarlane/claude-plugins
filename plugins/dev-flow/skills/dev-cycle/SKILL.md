---
name: dev-cycle
description: Carry one change from plan to merge through sub-agents — resolve the target (a work item, an investigation series, a plan file, or the current conversation), plan it when it needs one, route each dispatch to a model tier by explicit signals, delegate the build to a background agent in its own git worktree, gate the result through a fresh review sub-agent (a self-review for pure prose) with a capped fix loop, run the repo's checks, land it the way the user chooses (a local merge first, never a push unasked), and report in four lines. Use when the user says "dev cycle", "run the dev cycle on", "take this item to merge", "build this through sub-agents", "implement and review this", or wants one work item or plan carried to a reviewed, landed change without a standing librarian. Not for a session that owns a repo's whole stream of work (librarian-mode) or a hands-on plan-and-build session (investigate, implement).
disable-model-invocation: false
allowed-tools: Read, Write, Glob, Grep, Bash, Agent, AskUserQuestion, SendMessage, ListAgents, EnterWorktree
argument-hint: "[wi-id | slug | plan-path] [plan | review branch]"
---

# Dev cycle

One change, carried from plan to merge through sub-agents. This session is the
**orchestrator**: it resolves the run, routes, briefs, gates and lands, and never edits
the change itself. A caller such as `librarian-mode` reads this skill as its cycle spec and
supplies the run's bindings. Run standalone, it resolves them itself and asks the user a
few questions, each asked once: the cycle brief, the checks, how to land.

**Plugin root:** `${CLAUDE_PLUGIN_ROOT}`. Loading this skill fills in that absolute path; a
reference file read with a tool is not filled in, and the Bash tool's environment does not
carry the variable (https://code.claude.com/docs/en/plugins-reference § Environment
variables). A command in this skill's `references/` that runs a file of this plugin starts
`R="<plugin root>"; case $R in /*) …` and runs `"$R/…"`: put this path in `R`. The
guard refuses a root that is not absolute, so a root left unfilled runs nothing. Never run such a file as `scripts/…` or
`hooks/…` from the working directory, which is the checkout and may hold a file of that
name, and never run a command whose root is not an absolute path. The `librarian-mode` skill
states the same root.

## Critical

- **Nothing passes on an agent's word.** Every `DONE`, a plan-mode series included,
  goes through a fresh opus review sub-agent and the fix loop until `CLEAR` — Step 2
  rule 5's waiver excepted, which you review yourself; a change then also passes your own
  checks and diff reading before it lands.
- **You never edit the change**, and never fix a finding, not even a nit: a rejected result
  is re-dispatched with a sharper brief. Your only writes are the record sink, the cycle
  brief, a `.git/info/exclude` line (Step 3) and the merge.
- **Every Agent call names its role agent and carries a `model`.** An unrouted sub-agent
  inherits your model and your effort, often the dearest of both (Step 2).
- **One target, one worktree, one cycle.** Several items are several cycles; running them
  in parallel, and taking the next ready one when this lands, is the caller's business
  (`librarian-mode`'s Idle turn); a standalone run ends at its Report.
- **Bindings first.** Step 0 resolves every binding before any dispatch, except the
  terminal action, which a standalone run asks at Land. A caller's handoff missing one
  is a setup error: stop and name it.
- **Nothing outside the Ground binding is touched**; `.claude-sandbox/` and `.claude/` are
  never committed.
- **Never push, tag or open anything remote** unless the terminal action says so.

## Usage

`/dev-cycle [<wi-id> | <investigation-slug> | <plan-path>] [plan | review <branch>]`

| Target | Meaning |
|---|---|
| `<wi-id>` | A work item: acceptance, files, base, any `model:` or `effort:` pin; the record lines go into it |
| `<investigation-slug>` / `<plan-path>` | An existing plan — a series under `.claude-sandbox/investigations/<slug>/`, or any plan file. Skips Step 1, except in `plan` mode |
| *(none)* | The current conversation (Step 0.2) |

Modes:

- **full** (default): Steps 0–6.
- **plan**: Steps 0, 1, 4 and 6 — for a spike. It produces a reviewed investigation
  series; no worktree, and nothing lands.
- **review `<branch>`**: Steps 0, 2 (reviewer only), 4, 5 (conditional) and 6, against an
  existing branch — built by a human or an earlier run, and not necessarily the
  orchestrator's to change. Skips Step 1 and Step 3: Step 0 resolves the branch's own
  worktree and, with no item or plan, a one-line intent to grade against, instead
  (`references/bindings.md` §§ Review target, Intent). Step 2 routes the reviewer alone
  (rule 4). Step 4 dispatches the review-mode variant (`references/review-brief.md`
  § Review-mode variant). On `CLEAR`,
  Step 5 runs the review-mode Land (`references/bindings.md` § Landing: merges
  `<branch>` itself, never deletes it, cleans up only a worktree this cycle added). On
  `NEEDS_CHANGES` or `SHOW_STOPPER`, before any fix loop, ask once through the decision
  channel whether to dispatch an implementer for the findings — the fix loop needs one,
  and this branch may not be the orchestrator's to change; the one exception to Step 4.4
  and the Red flags' "escalating a finding the loop could resolve". Declined: report the
  findings under `changed:` and `open questions:` in Step 6, `$WI handoff <id>` noting
  findings were returned to the branch's author (no item: nothing further), and stop;
  nothing lands. Accepted: dispatch one with the review-mode fix variant
  (`references/agent-brief.md` § Review-mode fix variant), routed by Step 2, and continue
  the fix loop as `full` does.

There is no land-only mode: Land is the tail of `full` and `review <branch>`, and runs
only on a `CLEAR` recorded against the current HEAD sha.

## Step 0: Resolve the run

1. **Locate the main checkout and the store.**

   ```bash
   MAIN=$(git rev-parse --path-format=absolute --git-common-dir | sed 's#/\.git$##')
   ```

   The store, and `wi` to drive it: `references/bindings.md` § Store. No store is normal.

2. **Resolve the target.** A work item: `$WI show <id>` in full. A slug or plan path: read
   every file of the series, or the plan. **No argument:** write a short **cycle brief**
   from the conversation — goal, acceptance in one or two lines, files in scope, base,
   type (feature, bug, chore, refactor or spike) — show it, and ask once with
   AskUserQuestion: Proceed / Discuss / Reject. Discuss: revise and ask again. Reject:
   stop, nothing written. Proceed: `$WI add` it when a store exists (that item is the
   target), else write it to `<scratchpad>/dev-cycle/<slug>/record.md`. The add passes
   `--short-display-name "<plain name>"`, a name for the brief's goal in 3–6 words, with
   no id, no leading article and never the word "until", **40 characters or fewer**. An
   exit 1 naming `short_display_name` means it is over 40 characters and nothing was
   written: shorten it and re-run. Any other exit 1 is the call's own error (a title over
   120 characters, a dep or parent that does not resolve, a line break): fix that. An
   exit 2 naming `--short-display-name` means an older `wi`: file without the flag, and
   write the name from the title at each mention. **`review
   <branch>` mode with no other target:** skip the cycle brief — there is nothing to
   plan, the branch already exists; collect a one-line intent instead
   (`references/bindings.md` § Intent), in the same question as any other Step 0 ask.
   The record sink is `<scratchpad>/dev-cycle/<slug>/record.md`, `<slug>` being
   `<branch>` with every `/` written `-`, unless a work item or plan is also named.

   **The redirect** (the foundation bullet's rule 1, Step 1). A target tagged
   `foundation-phase` runs its own record when its foundation line — the latest
   `foundation <slug>: <kind>` Notes line, else its description's first line — is absent,
   `umbrella`, `lite` or `reopen <what>`; only a phase-kind line (`discovery`,
   `requirements`, `architecture`, `plan`) redirects to its `parent`, the umbrella U, and
   the run is U's. An untagged item whose words ask for the `foundation` skill is converted
   first, tag and ref only, and runs itself:

   ```bash
   $WI set <id> tags <its tags>,foundation-phase
   $WI set <id> refs <its refs>,<series path>
   ```

   A cycle brief that asks for one files U with `$WI add "Foundation: <project>" -t epic
   --tag foundation-phase --ref <series path> --json`. A series slug whose `INDEX.md`
   carries a `## Foundation` block runs that series' record: U, its block's `Item:`
   (a moved series whose `Item:` names no item here: the item the `foundation` skill's
   `references/state.md` § Finding the place, A moved series, resolves first;
   store-less, `<scratchpad>/dev-cycle/<slug>/record.md`, or while a reopen of the series
   is open, its record, `<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md`: open while
   its record `<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md` exists, or an `NN_reopen-<what>.md` serial exists, and the series holds no `reopen <what> closed` line, as the `foundation` skill's `references/state.md` § Finding the place,
   row 1, reads it; a missing record with an open serial is re-opened from the serial). No conversion
   and no add writes a `foundation <slug>:` line: U's line is the Frame's last write
   (rule 3).

3. **Resolve the ten bindings** from the caller, or standalone by
   `references/bindings.md`, the Record sink first: before anything below writes a line
   or adds a worktree, Step 0.4 reduces the record and the repository as they stand, so
   this run's own writes never read as an interrupted one. Checks standalone: a recorded
   `checks:` line, else `## Librarian` `Checks:` read only, else detect and ask once;
   record the answer as a `checks:` line; **never write CLAUDE.md**. When the brief confirm and the
   checks question are both due, ask them in one AskUserQuestion call. `review <branch>`
   mode also resolves the branch's own worktree here, instead of Step 3:
   `references/bindings.md` § Review target, and claims a named item here too (Step 3 is
   skipped): `$WI claim <id>` when it is not already yours.

   Then record the run itself, before any dispatch, as one `target: <mode> <ref>
   <workspace>` line — unless the record's last `target:` line is this run's, the same
   mode and ref, which a resumed run or a re-plan keeps (`references/record-lines.md`,
   `target:`); a build on a planned item writes its own `target:` line — after a cleared
   plan pair, once Step 0.4 has read S7 (`references/resume.md` § The state table, A build
   on a planned item). The mode is one bare word for the path this run takes: `review`
   for `review <branch>`; otherwise `plan` when the run takes Step 1's plan-agent bullet;
   otherwise `full`. The ref is the target
   as given; the workspace is **absolute** — the path `references/bindings.md` § Review
   target resolved (`review`), `"$MAIN"/.claude/worktrees/<name>` (`full`), or the series
   path (`plan`). Every later
   step reads it from this line, never rebuilding it (`references/record-lines.md`).
   When the target resolves to a foundation record (rule 1), Step 0.3 writes no `target:`
   line: the foundation loop writes each step's `target:` line, and that pair is the run's
   pair. Step 0.4 still reduces first, as above.

4. **Resume.** Reduce the record sink, as Step 0.3 found it before writing, to one
   state, then take the one action that state names: `references/resume.md`, the same
   table in every mode. S0 and S1 go on to Step 0.3's writes and then Step 1; so does S7
   on a cleared plan pair when this run builds on it, which writes and reduces again, to
   S1 (`references/resume.md` § The state table, A build on a planned item); any other
   state is an interrupted run taken up where its record stops — never re-planned,
   re-dispatched or re-landed past what the record says.

Expected output: one short paragraph — target, mode, base, checks, record sink, and the
resume state with the facts that selected it (`references/resume.md` § The resume
summary). When the record sink is the scratchpad run
record, say there too that the run is **not resumable outside this session**: a
scratchpad sink is session-scoped by contract (`references/bindings.md` § The ten,
Record sink).

## Step 1: Plan (when needed)

Runs for `plan` mode, a spike, and a feature with no plan. A bug, chore or refactor with
clear acceptance skips it, and so does a target that already has a series or plan file —
except under an explicit `plan`, which always runs it: there the existing series is what
the plan agent revises, by a new serial.

- **`plan` mode or a spike** — a run that reaches this bullet records mode `plan`
  (Step 0.3), whichever word was typed, because what follows is the same and nothing here
  reaches Step 3 or Land: dispatch one plan agent — `dev-flow:planner`, or `planner-deep`
  under an effort pin or on the xhigh trial's bump arm; `general-purpose` only as Step 2's
  fallback — routed by Step 2 with opus as its minimum (a plan is judgement) and the Model
  floor respected, with the plan variant in `references/agent-brief.md`: /investigate in
  its orchestrated mode (the `investigate` skill's § Running under an orchestrator),
  writing the series to the Series home; no worktree. Record the plan agent's report as
  soon as it comes back: `return: planner <STATUS> <series path>`
  (`references/record-lines.md`) — this bullet is that line's only writer for a planner,
  and a `BLOCKED` one carries its reason exactly as Step 3.5's does. Its `DONE` goes to
  Step 4 with the plan-review variant; a `NEEDS_CHANGES` goes back to the plan agent —
  resumed or re-dispatched as `references/fix-loop.md` says, and first through
  `references/model-routing.md` § The xhigh trial, which may enrol it, writes its
  `trial:` lines and checks each of its window's planner and plan-review dispatches at
  their return — which revises by a new serial per the `investigate` skill's
  `references/investigation-format.md`. After `CLEAR`, its blocking open questions go to
  the decision channel, with any fable cross-check offer
  (`references/model-routing.md` § Fable cross-checks), which never holds the build;
  then Step 6. With a work item: `$WI claim <id>` before the plan dispatch (unless
  already yours); after `CLEAR`, `$WI done <id> --note <series path>`, or
  `$WI handoff <id>` naming the series while blocking questions are open.
- **A foundation run** — a target the redirect (Step 0.2) resolves to a foundation
  record: an item tagged `foundation-phase`, a `plan` target whose item or brief asks for
  the `foundation` skill, or a series whose `INDEX.md` carries a `## Foundation` block.
  Its record is the umbrella's, U's item body (store-less, the scratchpad record, the
  series slug standing in for `<U>` in every ref, worktree and branch name below:
  `<slug>:<step>`, `<slug>-<step>`); the phase items it files hold the gate decisions (the
  `foundation` skill's `references/state.md` § The work item). It takes the bullet above
  with seven rules:

  1. **Redirect** — Step 0.2's, and Step 0.3 writes nothing on a foundation record. The
     librarian says the same in one line, and never dispatches a second cycle on a record
     its cycle holds.
  2. **The loop.** The loop starts wherever the `foundation` skill's `references/state.md`
     § Finding the place puts it, never at the Frame unconditionally, and goes on until
     that table says finished, or awaiting a hand edit (its rows 4a and 14a: nothing
     runs but U's handoff, rewritten to name every item still awaiting, and the run ends
     there). At each step it reads the table (first match wins); a
     reopen's record reads that file's § Reopens instead, rows R1–R4, and ends at
     R4. Then:
     - **The pair.** Keep the record's last pair when its ref is `<U>:<the step § Finding
       the place names now>` (a reopen's record: `<R>:<step>`); otherwise write that
       step's pair (rule 7). The keep yields to a gate answer that ends the pass. A pair is
       never kept when its gate decision was answered (c) revise, or (d) reopen and the
       reopen that answer keys is done (the `foundation` skill's `references/state.md`
       § The work item, A reopen, its key; store-less: the keyed record's `reopen <what>
       closed` line exists): the step
       writes a fresh pair with the same ref. **Where the fresh pass reads the answer**:
       its planner dispatch reads the operator's revise words from the last pair with the
       same ref that holds a `gate:` rider — the `answer N:` on the phase item that rider
       names (store-less, the `answer:` line in the last earlier pair with the same ref
       that holds one), or after a closed reopen the reopen
       serial, which it revises against — and its signal carries
       `foundation <phase>` (`references/agent-brief.md` § Foundation plan variant). On
       resume, a fresh pair with nothing after it is kept, so the answer is acted on once.
       **A pair mid-phase** (the `foundation` skill's `references/state.md` § Finding the
       place, Only at a phase boundary, its one list: a gate answer not yet acted on
       included) is kept as the current step's pair, whatever its ref: the loop reads
       § Finding the place only once it is resolved and writes no pair over it, and a
       revise or reopen answer in it is acted on first (in a `<U>:<step>` pair by the fresh
       pair above; in an older run's pair, in that pair). So while row 0's adopt path
       waits, the loop keeps the older pair as the current step's pair, whatever its ref,
       and writes no `<U>:<step>` pair.
     - **The claim.** Claim the step's item, `$WI claim <item>`, unless it is already
       yours, and never a done item: the phase item for a phase step and for its landing
       (the charter's: requirements; the architecture docs': architecture), U for the
       Frame, in lite and for the deferred docs, the reopen item in a reopen's record.
       Each step claims its item when it opens its pair. An item another session holds is never taken: ask through the
       decision channel before working that phase.
     - **A phase step**: one plan dispatch with `references/agent-brief.md` § Foundation
       plan variant: discovery, then requirements, then architecture, then the plan (`all`
       once for a lite run), each reviewed with the plan-review variant's foundation
       checklist, each phase in its own pair, under that pair's cap (rule 4). Each brief
       names the phase items and, in its `Provisional features:` line, every provisional
       feature the Frame parked or noted, or `none`.
     - **A landing step** (rows 4, 10, 12 and 13; a reopen's R2): Step 3 with
       `references/agent-brief.md` § Foundation landing variant, in the worktree
       `<U>-<step>` on branch `worktree-<U>-<step>` (a reopen's `<R>-<step>`), then
       Step 4 with the full review brief, its foundation landing checks included, then
       Step 5 with rule 5's close in place of its step 5. Its pair is `target: full
       <U>:<step> <worktree>`, a build pair (rule 4). **The landing is the one build
       allowed on a foundation series before gate G3**: its brief carries its own
       approach, the `foundation` skill's `references/artifacts.md` § Landing map, never
       /implement. While the series does not live in its owning repo, the step opens no
       pair and defers the landing instead (that skill's `references/state.md` § Landing,
       A repo not yet created). Under `Driver:
       session` the loop ends after a landing's close: the session takes the next step.
     - **A phase place under `Driver: session`** (the block's field: a standalone
       foundation session drafts that phase with the operator): the loop opens no pair,
       writes nothing, and reports "the session drives <phase>"; the run ends.
     - **Row 1, an open reopen**, ends U's loop: `$WI handoff U --next "reopen <what>
       (<reopen id>)"`, and the reopen is dispatched as its own target, its own record
       (rule 1); standalone, the session runs the reopen next and returns to U's run when
       it closes.
  3. **The Frame** (row 0) is the orchestrator's own step, like Step 0.2's cycle brief: it
     reads the claim, README, CLAUDE.md, any prior series and the store's open items, and
     raises one decision, recorded as a `decision:` under the `target: plan <U>:frame
     <series path>` pair, so a resume reads S1 and GATEs it: the size; the spike list and
     any waiver; the prior-art spike's research intensity; where the docs live (first run
     only); the pre-filed candidates to ask about, and the ones it parks unasked, for
     correction. On its answer, in order: file the phase items (or adopt them, row 0's
     adopt path), park the provisional features (the `foundation` skill's
     `references/state.md` § Provisional features), set U's
     deps (`$WI set U deps <its deps>,<plan item>`), and last write U's line, `$WI note U
     -- "foundation <slug>: <umbrella | lite>"`. A run that dies before the last write
     meets row 0 again: the Frame finds its answer already recorded, re-runs the filing
     (idempotent by foundation line) and writes the line, never asking again; the parking
     re-runs with the filing, idempotent by its key.
  4. **The cap, per pair.** A foundation record holds no `budget:` line and runs no spend
     check (answer 416). Each step's `target:` line opens its pair, and every count reads
     the current pair: ROUNDS, FRESH, RETRIES, VARIANT, the round tally's `must-fix:` lines
     and CAP (`references/resume.md` § The reduction). `references/bindings.md`
     § Decisions, What a cap ends in (§ Step 4.3) applies unchanged to each pair: a gate's
     phase pair (`target: plan <U>:<step>`) as a plan; a landing pair (`target: full
     <U>:<step> <worktree>`) as a build, so its exact-fix leftovers take one finish round,
     past the fourth review only through its guard, and anything else is raised. The Frame
     pair (`target: plan <U>:frame`) dispatches nothing and counts no review. Foundation adds only these:
     - **The `must-fix:` phase word** is `plan` in a phase pair and `build` in a landing
       pair (`target: full <U>:<step>`).
     - **A carry's home.** A phase pair's open findings are carried in two cases: a
       caller's stop and carry at the cap, or the end of a round the operator granted at a
       cap. Standalone, every plan cap is raised instead of stopped, so a standalone phase
       pair carries only at a granted round's end. The `findings: carried` block goes into
       the record: U's, a reopen's own, or store-less, the scratchpad record.
     - **After any carry**, the step's gate decision is raised with the carried findings,
       even at a `reported` gate (below).
     - **A fresh pair per pass.** A pair whose gate was answered with revise (option (c)),
       or with a reopen (option (d)) whose reopen, found by that answer's key (rule 2), is
       now closed, is never kept: the step
       writes a fresh pair with the same ref, and its count starts at zero (rule 2). A
       resume of the same step otherwise keeps its pair and its count.

     A reopen's record counts the same way, in its own `<R>:<step>` pairs.
  5. **The foundation close.** The discovery item closes when gate G0 passes, right after
     its line: `$WI done <discovery item> --note <series path>`. A landing's close
     **replaces Step 5.5**, in this order: right after Step 5.3's `landed:` line, the
     series' Landed line, one per doc set it landed (the `foundation` skill's
     `references/state.md` § The Foundation block, Landed); then, after the checks on the
     base and the cleanup (Step 5.3's checks, Step 5.4), `$WI done <phase item> --note
     <merge sha>`, unless it is already done. The charter landing closes the requirements item, and the architecture
     landing the architecture item; the deferred docs landing closes none. In lite and in a
     reopen's record a landing's close writes its Landed line and nothing else: no `$WI
     done` (the step claimed its item when it opened its pair, rule 2). The plan item closes after the filing, then U after the plan item; in lite U
     closes after the filing; neither closes while an item is awaiting a hand edit (that
     skill's `references/state.md` § Provisional features, Awaiting a hand edit), and the
     run ends on U's handoff. Under `Driver: session` each close then writes `$WI handoff
     <next phase item> --next "phase <kind>: the session drives it"`. In a reopen's record
     every step claims, raises on and closes the reopen item, never the original phase
     item, and only its R4 closes it. On a foundation record the landing tail closes this
     way and continues the loop (`references/resume.md` § The landing tail). A standalone
     landing whose Land is `Leave the branch` ends the run there: `$WI handoff <the step's
     item> --next` naming the branch (no item: none), then Step 6; once someone merges the
     branch, the merged-branch rule (the `foundation` skill's `references/state.md`
     § Finding the place, Resolved) resolves the landing.
  6. **Gate decisions on phase items.** Before raising a gate decision, read the phase item
     for an unanswered decision of that gate (its headline names `gate G<n>`): one found is
     reused, and only the rider is written. Otherwise `$WI raise <phase item>` (in a
     reopen's record, R). Either way the run's own record (a reopen's: R's) gets the rider
     `gate: G<n> decision N on <phase item>`
     (`references/record-lines.md`), read by `references/resume.md` § The reduction, fact
     7's gate-scoped arm; U never carries a copy, so `wi needs-input` lists it once. Holds
     are raised on U. Store-less there are no phase items and no `gate:` riders: every
     decision is in the record and read by the state-scoped arm.
  7. **The second `target:` writer** is the loop: it writes a phase step's pair as
     `target: plan <U>:<step> <series path>` and a landing step's as `target: full
     <U>:<step> <worktree>`, the worktree absolute (`references/record-lines.md`,
     `target:`).

  **At a `CLEAR`, or after a carry (rule 4), on gate G0, G1 or G2** U is handed off, never
  closed, whether or not blocking questions are open: put the gate decision to the operator
  (rule 6) when the Foundation block's Operator cell says `needed` (gates G0 and G1
  always), record its answer; on an approval write the gate's line, close the discovery
  item at G0 (rule 5: requirements and architecture close at their landing), run `$WI
  handoff U` naming the series and the next step, and go on with the loop — the next step
  of the same run, after G1 and G2 their landing, not Step 6. An answer to revise, or a reopen's
  return, opens a fresh pair (rule 2) and the gate re-runs. A reopen answer (d), offered at
  a full run's gates G2 and G3 only (the `foundation` skill's `references/gates.md` § 3; at
  G2 a change to architecture alone, and in lite any change, is (c) revise), files the reopen and claims it (that skill's
  `references/state.md` § The work item, A reopen; store-less, it opens the reopen's
  record), makes the phase item depend on it, and the loop meets row 1. A (d) answer that
  already has its reopen, keyed on this answer (an item recording `reopened by decision N`
  for this N; store-less, a reopen record whose first line is this pair's (d) `answer:`), is
  not filed again, only claimed when open and not yet yours; an open unkeyed `reopen
  <what>` item under U is adopted and keyed first (that file's § The work item, A
  reopen). The reopen re-runs only gates before the held gate (that skill's
  `references/gates.md` § 3, (d)), which stays U's; the reopen's record then runs by that file's § Reopens, rows R1–R4,
  and its R4 hands U back. An adopt answer at gate G0 ends
  the run as the `foundation` skill's `references/state.md` § The work item, After an
  adopt, says, then Step 6. After a carry the gate decision is always raised, a `reported`
  G2 included, with the carried findings verbatim. Its options are the `foundation`
  skill's `references/gates.md` § 3's: (a) approve, the findings carried into the plan's
  Acceptance (`references/bindings.md` § Decisions, What a
  cap ends in, step 2: every build dispatched from that series copies them, a landing
  excepted, `references/agent-brief.md` § Foundation landing variant), and the next
  phase's brief carries the `findings: carried` block (`references/agent-brief.md`
  § Foundation plan variant); (b) approve with holds; (c) revise (a fresh
  pair, rule 2); (d) reopen an earlier phase, at a full run's G2 and G3 only; (z) decide
  later. A gate passed this way
  gets a `G<n> passed <date> (<repo>#<N>)` line, never `reported`. **At gate G3**, at a
  `CLEAR` or after a carry, the plan decision always goes to the operator, showing the
  item set it files and carrying a short architecture summary when gate G2 was reported
  rather than approved (the `foundation` skill's `references/gates.md` § 3); after they
  approve it, file the work and close the plan item and U exactly as the `foundation`
  skill's `references/state.md` § The work item says, then Step 6.
- **A feature in full mode:** no separate dispatch; the implementer runs /investigate
  then /implement in its worktree, each in its orchestrated mode (each skill's § Running
  under an orchestrator), as the brief's dev-flow block directs
  (`references/agent-brief.md` § dev-flow).

## Step 2: Route

Route every dispatch to a role agent, `subagent_type: "dev-flow:<agent>"`, with the Agent
tool's `model` field on every call (`sonnet` | `opus` | `fable`; never haiku — mechanical
checks you run yourself). The agent file pins the effort and the field sets the model; the
agents and when each runs: `references/model-routing.md` § Profiles, with the tables and
worked examples. When the agent is not loaded, dispatch `general-purpose` with the same
`model`, recorded `inherit` — asked first under an effort pin
(`references/model-routing.md` § Fallback); below the quota reserve, its § Below the
quota reserve. This step routes dev-cycle's own dispatches — planner, implementer,
reviewer, and the fable cross-checks the operator accepts. The research plugin's skills
(`research`, `research-deep`, `research-refine`, `research-prune`,
`chain-of-verification`) and `deep-investigation` route by the research plugin's `research`
skill's `references/intensity-and-routing.md`, when it is installed; nothing here governs them, though `scout` serves both. Fix round n = the nth re-dispatch or
resume with findings = review round n+1; the cap: Step 4.3.

1. **Implementer: sonnet for mechanical edits**, on `implementer`. In a kit repo only the
   canonical kinds — pointer, path, link, frontmatter, catalog row or layout line,
   listing; elsewhere also wording that changes no behaviour. Every edit in the change
   must be one of these; when in doubt, opus.
2. **Implementer: opus for everything else**, on `implementer` with `model: opus` — any
   change to what a skill, agent, CLAUDE.md or doctrine rule does; a format bump;
   executable logic (hook, `scripts/`, tests, status line, settings write; any code when
   Ground holds product code); `marketplace.json`, or a plugin added, split, moved or
   retired; a recorded trade-off or judgement words that ask for one; a prior
   `NEEDS_CONTEXT`; any other kit-repo text. Work the operator called critical — the
   item or its refs quote the operator calling it critical, crucial, foundational or
   important, or asking for fable — goes to `implementer-critical` (opus high). The
   table: `references/model-routing.md` § Implementer. A planner is opus at least
   (Step 1), on `planner`.
3. **Fable is no implementer tier by signal.** It runs only under a `model: fable` pin
   (rule 8), or as a fable cross-check the operator accepted (rule 4).
4. **Reviewer: always opus, always fresh**, on `reviewer` (opus high), or `reviewer-light`
   (opus medium) for the one kind `references/model-routing.md` § Reviewer effort by kind
   names — a new sub-agent that never saw the implementer's conversation: never a fork,
   never the implementer resumed, never you (except rule 5's waiver). Resuming the same
   reviewer for its own re-review is fine. `review <branch>` mode's reviewer is opus too.
   **Fable cross-checks are offered with why, never dispatched unasked**
   (`references/model-routing.md` § Fable cross-checks).
5. **Review waiver: `review: self`.** Pure prose with no operational claim gets your own
   review instead of a reviewer (Step 4) — under `librarian-mode`, so does skill wording
   that changes no rule. The test, and what always keeps a reviewer:
   `references/model-routing.md` § Review waiver. When in doubt, a reviewer.
6. **A re-dispatch keeps the tier** and sharpens the brief. The one bump: a sonnet
   implementer goes to opus, re-dispatched fresh, at the fix round after a critical or
   high finding, and at fix round 2 whatever the severity. A resume keeps the agent file,
   and with it the model and the effort: a change of either file or model is a fresh
   dispatch (`references/fix-loop.md`). A tier never falls unasked: a `model: fable` pin
   that cannot run on fable, or an `effort:` pin whose `-deep` file is not loaded, is
   asked through the decision channel, never fallen back
   (`references/model-routing.md` § Fallback).
7. **Record each dispatch** in the record sink before the call:
   `dispatch: <role> <model> <effort> — <signal>`, the effort being the agent file's pin,
   or `inherit` under the fallback. Then, the moment the Agent call returns an id,
   append `agent: <role> <id> round <n>` under it (`references/record-lines.md`). A
   SendMessage that resumes an agent for a new round is recorded the same way, before
   it is sent: `dispatch: <role> <model> <effort> — resume` and `agent: <role> <same id>
   round <n>`, so every round opens with a phase line a resume can probe. The record,
   not `ListAgents`, is what a later turn or another session has to go on, and a
   `dispatch:` with no `agent:` under it says the call never returned one.
8. **The Model floor binding** — an operator's `model:` pin and its `effort:` pin — is a
   floor never overridden downward.
   - A `model:` pin is a floor for every role, reviewer included: a `model: fable` pin
     runs every role on fable.
   - An `effort: xhigh` pin sends every planner dispatch to `planner-deep`, and every
     implementer dispatch to `implementer-deep` — on opus, or on the `model:` pin when
     that is higher, even when the item's edits are canonical mechanical kinds or the
     operator called it critical. Sonnet at xhigh is no profile. Reviewers and
     cross-checks keep their files.
   - The two pins compose: `effort: xhigh` with `model: fable` is `planner-deep` with
     `model: fable`.
   - Where routing reads the Model floor as a tier, it means the `model:` pin. An
     `effort:` pin alone sets no tier.

## Step 3: Delegate

1. **Worktree**: `.claude/worktrees/<name>` on branch `worktree-<name>`, where `<name>` is
   the item id or the slug (a foundation landing's is `<U>-<step>`, Step 1's foundation
   bullet, rule 2), off the Base binding — EnterWorktree, the Agent tool's
   `isolation: "worktree"`, or plain git:

   ```bash
   git -C "$MAIN" worktree add .claude/worktrees/<name> -b worktree-<name> <base>
   ```

   Before adding it, if git does not ignore `.claude/worktrees/` (`git -C "$MAIN"
   check-ignore -q .claude/worktrees/x` fails), append `.claude/worktrees/` to
   `"$MAIN"/.git/info/exclude` (repo-local, never committed) and say so. Never edit
   `.gitignore`.
2. **Claim** the item, when there is one and it is not already yours: `$WI claim <id>`.
3. **Brief**: fill `references/agent-brief.md` from the bindings; send it to one
   background implementer — `dev-flow:implementer`, `implementer-critical` or
   `implementer-deep`, as Step 2 routes it — with the routed `model`; `general-purpose`
   only as Step 2's fallback.
4. **Return contract**: `STATUS` (`DONE` | `DONE_WITH_CONCERNS` | `NEEDS_CONTEXT` |
   `BLOCKED`) and the report shape in the brief.
5. **On return**: record it as `return: <role> <STATUS> <sha>` (`references/record-lines.md`),
   `<sha>` being the implementer's COMMIT, and merge its CHANGED into the record sink's
   cumulative `changed:` block (`references/bindings.md` § Undeclared files). `DONE` and
   `DONE_WITH_CONCERNS` go to Step 4. `NEEDS_CONTEXT`: record the answer as an `answer:`
   line, re-dispatch with it, at least opus. `BLOCKED`: write the reason on the
   `return:` line — `permission` or `setup`, read off the agent's own report — then
   `$WI block` when there is an item, and raise it through the decision channel; a
   `setup` failure is re-dispatched once fixed
   (`references/troubleshooting.md` § Dispatch and review), a `permission` one never.

## Step 4: Review

1. **Dispatch a reviewer**: one background `dev-flow:reviewer` agent (`general-purpose`
   only as Step 2's fallback), review-only, `model` per rule 4 — or, when rule 5's waiver
   holds for the full diff at this HEAD, review it
   yourself (`references/model-routing.md` § Review waiver) — briefed from
   `references/review-brief.md`, against what the producer returned — the sha, or the
   series path, on the last `return:` line (`references/record-lines.md`). In
   `review <branch>` mode before any fix round there is no producer and no `return:`
   line: review the tip of `<branch>` in the workspace the `target:` line records. Brief
   it with the commands from `references/review-checklist.md` plus the Checks binding —
   what you run at Land. A plan run's series gets the plan-review variant in
   `references/review-brief.md` instead; before **every** such review record the output
   of `sha256sum <series>/[0-9][0-9]_*.md` as a `baseline: <sha256 list>` line, and from
   the second review on read the previous one too — its diff names the serials the
   re-review is given (`references/record-lines.md`, `baseline:`).
2. **Severity scale** (defined in the review brief):
   - critical: data loss, security, breaks the harness or another plugin.
   - high: wrong on the main path; a failing or missing test for a claimed behaviour.
   - medium: incorrect docs or contract, a doctrine violation, a silent failure mode.
   - low / nit: style, naming, redundancy — the author may decline each with a reason.

   **Medium and above must be fixed.** A commit-subject finding is always low; a leaked
   secret in any committed content is critical (`references/fix-loop.md` § A leaked
   secret).
3. **Fix loop.** Verdicts are `CLEAR`, `NEEDS_CHANGES`, `SHOW_STOPPER` and `BLOCKED`; who
   is resumed and who is re-dispatched: `references/fix-loop.md`. An agent you resume is
   the one its `agent:` line names (`references/record-lines.md`) — SendMessage to that
   recorded id, never one remembered from this turn alone — after a cross-check, the
   `reviewer`'s, never the `cross-checker`'s (`references/fix-loop.md` § A NEEDS_CHANGES
   round) — with its `— resume` pair written first (rule 7); a re-dispatch writes a
   fresh `dispatch:` and `agent:` pair. A change of agent file or model is always a
   re-dispatch. Repeat until `CLEAR`.
   **The cap.** Rounds 1-3 open unasked; from the fourth counted review on, the cap holds.
   It ends in a plan's stop and carry, one finish round of exact fixes (past the fourth
   review only through its guard), or a raise with what the open findings would break and
   what a round costs in time, quota and attention (`references/bindings.md` § Decisions,
   What a cap ends in). Never argue a severity down.
4. **What escalates** through the decision channel is only a show-stopper with real
   impact: a `SHOW_STOPPER` verdict, a finding that changes the scope or reverses a
   recorded human decision, or a cap or a guard-stopped round that is raised (rule 3) —
   and a fable cross-check offer (rule 4), and each foundation `REOPEN:` line in a
   return's OPEN QUESTIONS or a verdict's NOTES, raised before the next dispatch or Land
   (`references/bindings.md` § Decisions, A foundation reopen). Everything else, critical included, is
   resolved inside the loop. The one exception: `review <branch>` mode's ask, before any
   fix loop, whether to dispatch an implementer (Usage) — mode entry, not a severity.
5. **Record the result** as `verdict: <V> round <n> at <sha>` — a self-review writes
   `review: self at <sha> — <why it qualifies>` directly above it — plus, on a
   `NEEDS_CHANGES` or `SHOW_STOPPER`, the reviewer's FINDINGS pasted verbatim as a
   `findings:` block (`references/record-lines.md`) — what a fix dispatch reads; after
   every counted verdict, the round tally's `must-fix:` line (`references/bindings.md`
   § The round tally). A `BLOCKED` reviewer is not a round
   and carries its reason in place of a round number — `verdict: BLOCKED at <token> —
   permission | setup`, the same closed set Step 3.5 writes. Also record: findings fixed,
   findings declined with reasons, the reviewer NOTES worth keeping, and each `REOPEN:`
   line in a return or the NOTES, verbatim, whatever the verdict. Reviewer
   questions you cannot settle go on Step 6's `open questions:`.

## Step 5: Land

Only after a `CLEAR` recorded against the current HEAD — the last `verdict:` line
(`references/record-lines.md`), whose `at <sha>` must equal
`git -C <workspace> rev-parse HEAD`.

1. **Run the checks yourself** in `<workspace>`: `references/review-checklist.md` plus
   the Checks binding. A verdict is not a check output. A run you send to the background
   is waited on as `references/long-running-work.md` says: on the process, never only on
   a success marker, and never without a bound.
2. **Read the diff** in full — `git -C <workspace> diff <base>...HEAD`, `<workspace>`
   being the `target:` line's absolute path, never rebuilt from the item
   id — against the repo's doctrine and the Workflow binding. A file outside declared
   Files in scope is a rejection, however good. With Files in scope
   `undeclared`, every changed file must carry the implementer's one-line reason and
   have survived the reviewer's per-file grading; one that did not is a rejection.
   `review <branch>` mode grades against the recorded Intent instead
   (`references/bindings.md` § Intent) — no per-file reason needed there.
3. **Take the terminal action.** A caller's binding as given. Standalone, ask once
   (`references/bindings.md` § Landing): `Merge to <base> locally, no push` first, then
   `Leave the branch`, then `Merge and push`. Merging needs the main checkout on the
   base, with no merge pending: when `git -C "$MAIN" rev-parse -q --verify MERGE_HEAD`
   succeeds, stop and follow `references/troubleshooting.md` § Landing, "A merge left
   uncommitted in the main checkout". Dirt the cycle wrote itself — the record sink or
   store, the Series home, `.claude/worktrees/` — never blocks a merge; any other dirt
   the merge would touch or the user owns means stop and ask, never stash
   (`references/troubleshooting.md` § Landing):

   ```bash
   git -C "$MAIN" merge --no-ff -m "<message>" worktree-<name>
   ```

   `review <branch>` mode merges `<branch>` itself in place of `worktree-<name>`
   (`references/bindings.md` § Landing). The message, with any `subject-fix:`:
   `references/fix-loop.md`. A conflict: never resolve it yourself — `git -C "$MAIN"
   merge --abort`, record it as a finding, and re-dispatch it into the fix loop
   (`references/fix-loop.md` § A merge conflict). **The moment the merge succeeds**,
   append `landed: <merge sha>` to the record sink (`references/record-lines.md`) —
   before anything else, so a run that dies after the merge still says it landed. Then
   re-run the checks on the base. A red one there is no longer a fix-loop finding — the
   merge has landed: follow `references/troubleshooting.md` § Landing, "A check is red on
   the base after the merge". The cycle pushes nothing past it; under a librarian it goes
   on the Report's `decisions needed:`, and the push is the librarian's call. `Merge and
   push` pushes only after the `landed:` line and green checks on the base.
4. **Clean up**, only when merged and the worktree is clean: `git worktree remove` it and
   `git branch -d` the branch. A dirty worktree is never removed: report it and ask.
   `review <branch>` mode never deletes `<branch>` and removes only a worktree this cycle
   added itself (`references/bindings.md` § Landing).
5. **Close the item**: `$WI done <id> --note <merge-sha>` (a foundation landing closes by
   Step 1's foundation bullet, rule 5, instead), after the `landed:` line step 3 wrote, so a run that dies between the two still says it landed. The last
   piece of a multi-item capability then gets the post-landing offer (rule 4). For
   `Leave the branch` nothing merged: no `landed:` line, and `$WI handoff <id>` with `--next` naming
   the branch instead.

A red check or a doctrine miss before the merge (steps 1–2) stops the landing:
`$WI handoff <id> --blocked "<what>"` (no item: a `blocked:` line in the record sink), and
it re-enters the fix loop as a finding, counting toward the cap. **Never merge to make a
check pass later.**

## Step 6: Report

Four lines, no headings:

```
changed: <plain name> (<tag>) — <what, one clause>; <files>
verified: review <CLEAR after N fix round(s)[, k finish]> (impl <tier>, review <tier>[; weekly <u>% used]); <each check and its outcome>; <landed: merge sha | branch left | pushed>
open questions: <list, or none>
decisions needed: <numbered list, or none>
```

The weekly reading on `verified:` is the latest one the run took (a guard's or a round
ask's); it is left out when the run took none.

The plain name is the item's `short_display_name` when it is set; otherwise write one from
its title at each mention (the `operator-interaction:plain-names` skill, when loaded), and
store nothing. The tag is the id's last four hex. A target with no item — a series, a plan
file, a reviewed branch, a scratchpad record — has no tag, so its plain name stands alone.
The full id stays where agents read it: the record sink and every `wi` call.

A self-review (Step 2 rule 5) writes `self` for the reviewer's tier (figures illustrative):
`verified: review CLEAR after 0 fix rounds (impl sonnet, review self); …`.

`verified:`'s merge sha comes from the `landed:` line Step 5.3 recorded
(`references/record-lines.md`), never memory.

`plan` mode reports the series path on `changed:`, its review on `verified:`, blocking
questions under `decisions needed:`.

When the session lists `operator-interaction:plain-names`, load it before writing the
Report; `changed:` names the item by it.

With the `operator-interaction:decisions` skill in the session, `decisions needed:` names
the numbers, each with the recommended option's effect at that skill's tag size, its letter
first (`46 (→ (a) preview up in about 4 minutes)`), and the decisions follow the four lines, written per that skill
(`references/bindings.md` § Decisions) — last in the message, after any push outcome and
team summary.

`Merge and push` (Step 5.3) adds a team summary after the four lines:
`references/bindings.md` § Landing.

## Red flags

Stop when you catch yourself:

- **Fixing instead of re-dispatching** — editing the change, fixing a finding, or
  resolving a merge conflict yourself.
- **Landing without a `CLEAR`**, or on a `CLEAR` for an older sha.
- **Merging without running a check yourself.**
- **Escalating a finding the loop could resolve** — a human hears show-stoppers, scope
  changes, a raised cap and a foundation reopen, never a medium. (`review <branch>` mode's
  before-any-fix-loop ask is the one exception — Usage.)
- **Dispatching unrouted** — an Agent call with no `model`, or no `dispatch:` line
  behind it; `general-purpose` while the role agent is loaded; an implementer sent to
  fable with no pin; a reviewer below opus; an `effort:` pin's planner or implementer on
  a file below xhigh; a fable cross-check the operator did not accept.
- **A reviewer that saw the build** — a fork, the implementer resumed as its own
  reviewer, or you reviewing outside rule 5's waiver (skill text, bar `librarian-mode`'s
  rule-free wording, CLAUDE.md, an agent, a script, any operational claim).
- **Pushing unasked**, writing CLAUDE.md to save the checks, or guessing a caller's
  missing binding.
- **Naming quota or time left to a producer or reviewer**, or asking them to hurry to save
  it, in any brief or message (`references/bindings.md` § Never in a brief).

## Examples

- **`/dev-cycle` after discussing a wrong flag in the CLI docs.** A bug brief, one file;
  the checks question rides in the same dialog. No store: scratchpad record. No plan;
  sonnet implementer, opus reviewer — a flag is an operational claim, so no waiver;
  `CLEAR`; the user picks the local merge.
- **`/dev-cycle <id>`, a feature adding a hook that blocks commits.** Opus for both
  roles (executable logic); the implementer investigates, then implements; one fix
  round; `CLEAR`; land.
- **`/dev-cycle <id>`, reflowing two paragraphs of `docs/overview.md`.** Pure prose, no
  operational claim: sonnet implementer, then your own review — `review: self`, `CLEAR`;
  land.

Per-dispatch routing examples: `references/model-routing.md` § Worked examples.

## Troubleshooting

`references/troubleshooting.md` — bindings, the store, dispatch and review, resuming,
landing.
