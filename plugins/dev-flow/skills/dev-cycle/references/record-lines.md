# Record line shapes

Fixed shapes for the lines the steps append to the record sink; every step that writes
one uses this exact shape, and each shape below names the step, or steps, that write it —
**one writer per role**, so that no two steps can write the same line about the same
thing. Five shapes have more than one writer, each for a different role: `return:` (SKILL.md
§ Step 3.5 for an implementer, § Step 1 for a planner), `answer:` (`bindings.md`
§ Decisions for a raised decision, SKILL.md § Step 3.5 for a `NEEDS_CONTEXT`),
`dispatch:` and `agent:` (SKILL.md § Step 2 rule 7 for the cycle's own roles; the
dispatching caller for a `scribe`, a `scout` or a cross-check, below; a research skill's run
for its own roles, below), and `target:` (SKILL.md § Step 0.3 for every record but a
foundation record, the foundation loop for that one, below). The record is a log, read in the order it was written, and what
`resume.md` reads to take an interrupted run up again; a line that is missing reads there as
not recorded:

- `dispatch: <role> <model> <effort> — <signal>` — three writers, by role:
  - **the cycle's roles** — `implementer`, `planner`, `reviewer` —
    SKILL.md § Step 2 rule 7, written before every dispatch, and before every SendMessage
    that resumes an agent for a new round, as `dispatch: <role> <model> <effort> —
    resume` (SKILL.md § Step 4.3 writes it through rule 7), so that no round opens without
    a phase line;
  - **a helper line** — role `scribe` or `scout` — the caller that dispatches a helper or
    a read-only question outside a cycle's roles (a librarian's card render, brief fill,
    summary, `dig into` or diagnostic; `model-routing.md` § Profiles), written before
    that Agent call. A helper line is a **rider**, never a phase line: it never opens or
    moves a round, and a decision recorded before it stays after the cycle's last phase
    line, where the GATE reads it (`resume.md` § Phase lines and riders). A
    **cross-check** is a helper line too: role `cross-checker`, or `reviewer` with the
    signal `cross-check stand-in (…)`, dispatched on an operator's accepted offer by the
    orchestrator that made it (`model-routing.md` § Fable cross-checks). A record written
    before cross-checks became riders may carry a `cross-checker` phase line
    (`resume.md` S3b).
  - **a research run's line** — role `research-lane`, `research-verifier`, `scout` or
    `synthesis` — a research skill's run recording onto an item it filed or was named
    (`--item`), written before each Agent call (the research plugin's `research` skill's
    `references/intensity-and-routing.md` § Recording), with its `agent:` lines. Each is a
    helper line: a **rider**, never a phase line (`resume.md` § Phase lines and riders).

  The fields:
  - `<role>` is one role word: `scribe`, `scout`, `implementer`, `planner`, `reviewer` or
    `cross-checker`; on a research run's line, `research-lane`, `research-verifier`,
    `scout` or `synthesis`.
  - `<model>` is the per-call model: `sonnet`, `opus` or `fable`.
  - `<effort>` is the dispatched agent file's pin, `low` | `medium` | `high` | `xhigh`,
    or `inherit` when the fallback dispatched `general-purpose` at the session's effort
    (`model-routing.md` § Fallback). With the role it names the file, one role at one
    effort per file: `planner xhigh` is `planner-deep`, `reviewer medium` is
    `reviewer-light`, `cross-checker xhigh` is `cross-checker-deep`.

  A line written before the effort field existed, its model followed directly by the `—`,
  reads as **effort unrecorded**, never as a malformed line.
- `agent: <role> <id> round <n>` — SKILL.md § Step 2 rule 7, written as soon as the Agent
  call returns an id, directly under the `dispatch:` line it belongs to, with the same
  role word; under a `— resume` dispatch it repeats the resumed agent's id with the round
  it now serves. Under a helper line the caller writes `agent: <role> <id>`,
  with no round: a rider too, never in a resume's generation. A research run's `agent:`
  line carries its own run round (the research plugin's `research` skill's § Recording) and is a rider all
  the same: its role word is never a cycle role.
  `<n>` is the
  round that dispatch serves (the first build or the first review is round 1). It is what
  SKILL.md § Step 4.3 resumes an agent by and what a caller copies into a handoff: an id
  that lives only in `ListAgents` is gone with the process, so the record carries it. A
  `dispatch:` with no `agent:` under it means the Agent call never returned an id.
- `return: <role> <STATUS> <token>` — SKILL.md § Step 3.5 for an **implementer** and
  SKILL.md § Step 1 for a **planner** (`plan` mode never reaches Step 3, so Step 1 is its
  only producer-return writer), written as soon as the producer's report comes back.
  `<STATUS>` is its `DONE` | `DONE_WITH_CONCERNS` | `NEEDS_CONTEXT` | `BLOCKED`;
  `<token>` is the implementer's COMMIT sha, or the series path a planner wrote. A
  reviewer's return is its `verdict:` line below — it never gets a separate `return:` of
  its own. A `BLOCKED` carries a reason, below.
- `verdict: <V> round <n> at <sha>` — SKILL.md § Step 4.5, written as soon as a
  **reviewer's** report comes back, or the orchestrator's own review ends under the
  waiver (the `review: self` line directly above it says which). `<n>` is the review
  round, counted only for `CLEAR`, `NEEDS_CHANGES` and `SHOW_STOPPER` — a `BLOCKED` never
  reached a verdict on the change, so it is never a round (`review-brief.md` § Verdict
  meanings) and carries a reason in place of its round number, below. `<sha>` is the HEAD
  reviewed for a change; for a **plan-mode** review, in its place: `at <series path>`
  (the review covers the whole series, not one sha) — a finding's own file:line still
  names the serial, and `baseline:` below, not this field, is what says whether the
  series has moved.
- The **`BLOCKED` reason**, on a `return:` and a `verdict:` and on no other line:

  ```
  return: <role> BLOCKED <token> — permission | setup
  verdict: BLOCKED at <token> — permission | setup
  ```

  `<token>` is what the dispatch was pointed at — the HEAD it was given, or the series
  path — and on a `BLOCKED` it is a **locator only**, saying what the setup failed on. It
  is never a freshness token: a `BLOCKED` reached no verdict on the change, so nothing
  compares it against anything. Where the writer has no such value (a reviewer blocked
  before it could read the workspace), it writes the workspace instead, and never
  fabricates a sha.

  The reason is a closed set of two values, taken from the agent's own report by the step
  that writes the line, never widened and never invented by a reader. `permission` is the
  permission-denial case (`troubleshooting.md` § Dispatch and review): never
  re-dispatched, always a decision for a human. `setup` is everything else — the brief,
  the worktree, the environment — fixable and re-dispatchable within `fix-loop.md`'s
  limit, and not a round. **A `BLOCKED` line with no reason reads as `permission`**, the
  conservative value, so a line written before this shape existed still has one.
- `baseline: <sha256 list>` — SKILL.md § Step 4.1, written before **every** plan review,
  the first and each re-review alike, with no condition: the output of
  `sha256sum <series>/[0-9][0-9]_*.md` over the serials that review covers. Step 4.1 also
  **reads** the previous one where there is one — from the second plan review on — and
  diffs the fresh output against it: the serials that changed are the ones the planner
  added or rewrote since the review being re-run, and they go into the re-review brief's
  "Files changed, with reasons" slot (`fix-loop.md` § A NEEDS_CHANGES round). A plan
  re-review pastes `none` there only when no earlier `baseline:` exists to diff against —
  a record written before this line existed. The `verdict:` line's `at <series path>`
  cannot say this, naming the series and not its state. A list that has not moved means
  the planner wrote nothing; that is a finding for the re-review, not a new baseline.
- `review: self at <sha> — <why it qualifies>` — SKILL.md § Step 4.5, written directly
  above the `verdict:` of a round the orchestrator reviewed itself under Step 2 rule 5's
  waiver: pure prose with no operational claim (`model-routing.md` § Review waiver).
  `<sha>` is the HEAD it reviewed, the same as the verdict's; the clause names the test
  it passed — a doc only, and no command, host, path, permission, config value or rule
  agents follow touched; or, under `librarian-mode`'s wider reading, `rule-free skill
  wording:` with the kind and why it changes no rule (the `librarian-mode` skill's
  `references/decide-alone.md` § Trivial documentation). It has no `dispatch:` or
  `agent:` pair, since nothing was dispatched. A `verdict:` with no `review: self` above it was a reviewer's.
- `findings: …` — SKILL.md § Step 4.5, written together with a `NEEDS_CHANGES` or
  `SHOW_STOPPER` verdict: the reviewer's FINDINGS section, pasted verbatim, one line per
  finding in the reviewer's (or the self-review's) own numbering — the source
  `fix-loop.md`'s NEEDS_CHANGES round hands to the fix dispatch unchanged. One more
  writer, a different role: the orchestrator that ran an accepted cross-check writes its
  accepted findings onto the build's item as `findings: cross-check (<stage>) — …`, a
  rider no verdict carries, which the build's next review brief pastes for that reviewer
  to rule on (`model-routing.md` § Fable cross-checks). A finding's `Fix:` clause
  (`review-brief.md` § Report back) rides inside it verbatim; only `bindings.md`
  § Decisions, What a cap ends in, reads it.
- `findings: carried — <finding, its severity, verbatim>` — `bindings.md` § Decisions,
  What a cap ends in: written by the orchestrator onto the plan item when a plan stops and
  carries — at a cap or from its fourth review with no high left — or ends a granted plan
  path, one line per open finding; a rider no verdict carries, never read by the GATE but
  read by resume's S11 (`resume.md`). Every build of that series copies the lines into its
  brief's Acceptance (`agent-brief.md`).
- `REOPEN: <the artifact> — <the reopen> — <why>` — SKILL.md § Step 4.5 for a verdict's
  line, and for a return's as the return is recorded (Step 3.5): each such line in an
  implementer's OPEN QUESTIONS or a reviewer's NOTES, copied verbatim whatever the verdict, before it is raised (`bindings.md` § Decisions, A foundation reopen). A rider.
- `reopen: carried — REOPEN: <the artifact> — <the reopen> — <why> — filed as <reopen id |
  open questions>` — `bindings.md` § Decisions, A foundation reopen: written by the
  orchestrator onto a build's item when the operator answers that the build carries a
  foundation reopen, the `REOPEN:` line as the agent reported it. A rider: never a phase
  line, never a `findings:` line, and nothing in resume reads it; the `decision:` and
  `answer:` pair is the decision's record.
- `must-fix: <UTC> <phase> after review <n> — <m>` — `bindings.md` § The round tally, run
  by SKILL.md § Step 4.5 and `resume.md` S9; a rider, one unindented line. `<UTC>` is
  `YYYY-MM-DDTHH:MMZ`. `<phase>` is `plan` or `build`. `<n>` is the phase's counted review.
  `<m>` is an integer or `?`.
- Older records carry `budget:` and `cost:` lines (a phase's dollar budget and spend
  checks, retired by answer 416). They are riders read by nothing in the cycle, except
  `bindings.md` § Decisions' two legacy clauses and § The round tally; usage-report reads
  them on older records.
- `decided:` — the shape in the `librarian-mode` skill's `references/decide-alone.md`
  § The record; the writer is the caller. A standalone run writes none.
- `target: <mode> <ref> <workspace>` — SKILL.md § Step 0.3, **every mode**, written before
  any dispatch. **The second `target:` writer** is the foundation loop (SKILL.md § Step 1,
  the foundation bullet, rules 2 and 7), on a foundation record only, where Step 0.3 writes
  none: it writes each step's pair, a phase step's `target: plan <U>:<step> <series
  path>` and a landing step's `target: full <U>:<step> <worktree>` (store-less
  `<slug>:<step>`, a reopen's record `<R>:<step>`), keeps the last pair on a resume of the
  same step, and writes a fresh pair with the same ref after a gate answered revise or a
  closed reopen.
  - `<mode>` is one bare word, `full` | `plan` | `review` — **one token wide in every
    mode**, since `review <branch>`'s branch is already `<ref>` and the line would
    otherwise carry it twice and shift the fields a reader counts. It is recorded, never
    inferred later, and it names **the path the run takes, not the word the user typed**.
    Decide it in this order: `review` when the invocation was `review <branch>`;
    otherwise `plan` when the run takes SKILL.md § Step 1's plan-agent bullet, which
    produces a series, reviews it with the plan-review variant and ends at Step 6 without
    a worktree; otherwise `full`. Keying on the bullet rather than on the word "spike" is
    what keeps a spike whose target already has a series — which skips Step 1 and goes on
    to Step 3 and Land (SKILL.md § Step 1's preamble) — recorded as the `full` run it is.
  - `<ref>` is the target as the run was given it: the branch (`review`), or the
    item id, series slug or plan path (`full`, `plan`). It says what was asked for; the
    workspace says where the work is.
  - `<workspace>` is the **absolute** path the run's work lives at, and it is written
    absolute even when the command that made it took a relative one: the path `bindings.md`
    § Review target resolved (`review`), `"$MAIN"/.claude/worktrees/<name>` for the
    worktree SKILL.md § Step 3.1 adds (`full`), or — a plan run having no worktree — the
    series path under the Series home. A later step, or a later session, runs
    `git -C <workspace>` from a working directory this one cannot predict, so a
    repo-relative path here resolves against the wrong tree.

  Every later step reads the workspace from this line instead of reconstructing it. The
  line also opens a phase, and `resume.md`'s ROUNDS counts from the last one. A new plan
  run on a plan that already cleared, with no build since, is the same mode and ref: it
  writes no new `target:` line, and its reviews count on from the existing one. A build on
  that plan is mode `full`: its line is written after Step 0.4 reads the cleared plan pair
  as S7, and the record is reduced again (`resume.md` § The state table, A build on a
  planned item).
- `intent: <one line>` — `bindings.md` § Intent, `review <branch>` mode with no item or
  plan
- `decision: <question> — options: <a> | <b> | <c>` — `bindings.md` § Decisions, written
  before a decision is raised. **Self-contained**: the question in full — for an ask for
  another round, with its justification (`bindings.md` § Decisions) — and its options in
  letter order, the recommended one marked `[recommended]`, so that a reader who was not
  in the session that raised it can put it to a human verbatim. Under a caller it
  composes as `decision N: <question> — options: …`, so the caller's numbered channel is
  unchanged.
  **Two tags exist**, each a fixed identifier, not a kind; every other decision is
  untagged. SKILL.md § Usage's `review <branch>` ask, whether to dispatch an
  implementer for the findings, is written
  `decision: dispatch-permission — <question> — options: <a> | <b>`; a fable cross-check
  offer (`model-routing.md` § Fable cross-checks) is written
  `decision: fable-offer — <question> — options: …`. Under a caller the tag follows the
  number of `decision N:`. A tag lets a later reader find that decision by name; what
  the dispatch permission's answer scope is, `bindings.md` § Decisions says, and the
  GATE never reads a `fable-offer` pair (`resume.md`, GATE).
- `answer: <decision> — <reply>` — `bindings.md` § Decisions and SKILL.md § Step 3.5 (a
  `NEEDS_CONTEXT` answer), written as soon as the reply arrives; `<decision>` repeats the
  `decision:` line's question (or, for a `NEEDS_CONTEXT`, the question) — for a
  tagged decision, its tag instead: `answer: dispatch-permission — <reply>`,
  `answer: fable-offer — <reply>`. A caller's
  numbered pair — librarian-mode's `decision N: …` and `answer N: <reply>`, matched by
  `N` — is the same pair and is read the same way; its `answer N:` carries no tag, the
  number already pairing it. Under a caller whose session loads the
  `operator-interaction:decisions` skill, a natural-language reply is recorded with the
  echo's reading, `answer N: <reply> (read as: <reading>)`.
- A caller's stored card — under librarian-mode with the `operator-interaction:decisions`
  skill, `decision N:` is followed by indented lines, `raised:` and the `card:` line naming
  its card record (a legacy card: the card itself as indented lines), as the
  `librarian-mode` skill's `references/decisions.md` § What the store records gives them.
  Indented lines are
  not record lines: nothing matches them as `decision`, `answer` or `wake`, and `wi
  needs-input` reads only the headline.
- `gate: G<n> decision N on <phase item>` — SKILL.md § Step 1, the foundation bullet, rule
  6: written onto the run's own record (a reopen's: R's) when a gate decision is raised
  on (or reused from) its phase item, which in a reopen's record is R. A rider, never a headline: the decision and its `answer N:` or `wake N:`
  lines sit on the phase item, so `wi needs-input` lists it once, and `resume.md` § The
  reduction, fact 7's gate-scoped arm, reads them there.
- `wake N: <time | event | next Report>` — a caller's deferral ("decide later") of
  `decision N:`, written when the operator defers it (also `hold` and `dig into`)
  (librarian-mode's `references/decisions.md`). It is not an answer: `decision N:` stays
  pending, and `wi needs-input` still lists it. A decision deferred again gets another `wake N:`; **the last
  `wake N:` in the item wins**, found by `grep -n '^wake N:' <item>` taking the last hit.
  The Idle turn's Groom row shows it, and the decision is put to the operator again when
  it fires. A `decision:` with no matching `answer:` is **pending**
  (`bindings.md` § Decisions says what a run does with one), and an answered one is never
  raised again while its answer is in force (the same section).
- `shown N: <UTC time> <chat | page | doc> [rev <rev>]` and `seen N: <UTC time> <turn | page | doc>` —
  a caller's record of each showing of `decision N:` and of the operator's turn (or page
  or doc answer) that saw it, appended by the session that displays the decision, never
  by a dispatched agent (librarian-mode's `references/decisions.md` § What the store
  records). The shape, how they are read (first and last by position; seen after the last
  showing by file order), and the hold on `seen N:` lines are the `work-items` format
  reference's § Shown and seen. The cycle itself writes neither, and neither is an answer:
  `decision N:` stays pending.
- `spent:` — written and read by `resume.md` (§ The GATE), and by nothing else.
- `trial: xhigh-planner <bump | control>` and
  `trial: xhigh-planner <bump | control> excluded — <reason>` — both written by the trial
  routing step, `model-routing.md` § The xhigh trial, which SKILL.md § Step 1 runs before
  a planner round and at each window dispatch's return, and by nothing else. The first
  goes in before the first planner dispatch of a trial unit's window; the second, when a
  window dispatch's transcript shows another effort than its arm's, at that dispatch's
  return, the reason naming the dispatch and the effort seen (`planner showed xhigh
  (fallback)`), or when a bump round steps down, with the reason `below the quota reserve`
  (`model-routing.md` § Below the quota reserve). An item that is no trial unit carries
  neither. Each is one unindented line, since the trial's count reads them with `grep -x`
  and `grep '^trial:'`.
- `cross-check: <stage> <high | xhigh | stand-in> <n> accepted highs <UTC time>` —
  written by the orchestrator that dispatched a cross-check, when it returns, and by
  nothing else: it is the rider's return. `<stage>` is `plan-stage` (a research
  synthesis's included), `estate-wide`, `post-landing` or `at-the-cap`; `stand-in` marks
  the author rule's opus review; `<n>` is the number of its high or critical findings the
  opus `CLEAR` missed that the orchestrator accepts, `0` for a `CLEAR`; the time is
  `YYYY-MM-DDTHH:MMZ`. A dropped cross-check writes `<n>` as `dropped`: not a trial. The
  keep rule counts only `plan-stage high` and `plan-stage xhigh` lines with a numeric
  `<n>`, the first 8 by time over the stores (`model-routing.md` § Fable cross-checks), so
  each is one unindented line.
- `cross-check-rulings: …` — SKILL.md § Step 4.5, written directly under the `verdict:` of
  a review that was given a `findings: cross-check` block, whatever the verdict: the
  reviewer's CROSS-CHECK section pasted verbatim, one line per pasted finding, `stands
  (FINDINGS #<k>)` or `withdrawn — <reason>` (`review-brief.md`).
- `landed: <merge sha>` — SKILL.md § Step 5.3, written the moment Land's merge succeeds —
  before the checks on the base, any push, cleanup and `$WI done`. It is the record's
  only evidence that a target reached a merge, and SKILL.md § Step 6 reports it on the
  `verified:` line. `Leave the branch` lands nothing and writes no `landed:` line.
- `checks:`, the `changed:` block — `bindings.md` §§ Checks, Undeclared files
