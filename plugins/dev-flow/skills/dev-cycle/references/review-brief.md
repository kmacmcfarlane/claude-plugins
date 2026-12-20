# Review brief template

The dispatch brief for the review sub-agent that gates one change between the
implementer's return and Land. Fill every placeholder from the run's bindings
(`bindings.md`); delete nothing except the store lines when there is no work item, and
What to do's foundation step when the build is not under a foundation (`bindings.md`
§ Decisions, A foundation reopen). The
reviewer starts with none of the orchestrator's context and none of the implementer's, and
must be able to review from this text alone. Send it as the prompt of one background
`dev-flow:reviewer` Agent (opus high), or `dev-flow:reviewer-light` (opus medium) for the
kind `model-routing.md` § Reviewer effort by kind names — for a fable cross-check the
operator accepted, `dev-flow:cross-checker` or `dev-flow:cross-checker-deep` (§ Fable
cross-checks); `general-purpose` only as `model-routing.md` § Fallback says. The reviewer
is review-only: it never edits, never commits. The orchestrator sets the `Model:` line
from SKILL.md § Step 2 rule 4 — always opus, or fable under a `model: fable` pin or as an
accepted cross-check — and passes the same value to the Agent tool's `model` field; a reviewer
is never routed below opus, and an `effort:` pin never moves it off `reviewer` (rule 8).
The reviewer is always a fresh agent: never a fork and never the implementer resumed.
A `findings: cross-check (<stage>)` block on the item since the last verdict is pasted
under "The implementer claims" for the reviewer to rule on: each that stands goes in its
FINDINGS, and its CROSS-CHECK line rules on every one, whatever the verdict
(`model-routing.md` § Fable cross-checks).

The prohibitions, the severity scale and the report shape are fixed. The check commands vary
with what the change touches — take them from `review-checklist.md`, the same list the
orchestrator runs again at Land, including its section 4's Checks binding. The Prohibitions'
"Never send a signal" bullet is a word-for-word copy of the one in `agent-brief.md`, the
rule's home (its paragraph "The stop rule's home"); change it there first. The
`## Long-running work` section takes the block in `long-running-work.md` § The rule,
pasted verbatim, in every variant below; that file is the rule's one home.

**Never in a brief** (`bindings.md` § Never in a brief): never tell a producer or reviewer
how much quota or time is left, or that quota is short, and never ask them to hurry or be
brief to save it, in a brief, a resume message or a fix-round message. Pacing is the
orchestrator's to read, never the agents'. That holds for the template and every
variant below — the re-review, review-mode and plan-review variants, and a cross-checker's
brief. A reviewer told the quota is short grades to the quota, not to the change.

---

```
You are reviewing one change to this repository. You find problems; you do not fix them.
Work ONLY inside this directory, read-only:

  WORKTREE=<the workspace the record's `target:` line carries (record-lines.md), as written>

First verify it exists and is on branch `worktree-<name>`
(`git -C $WORKTREE branch --show-current`). If not — or if any placeholder in this brief is
unfilled — stop and report BLOCKED with the reason: that is the orchestrator's setup to
fix, not a finding about the change.

## Under review

Base branch: <the Base binding>
Commits:     git -C $WORKTREE log --oneline <base>..HEAD
             <list them: sha and subject; a fix round adds commits, never amends>
Full diff:   git -C $WORKTREE diff <base>...HEAD

<with a work item:>
Item: <id> — <title>
Store: export WORK_ITEMS_ROOT=<absolute path of the store> WI_ROOT=<the same path>
CLI:   WI="python3 <absolute path of wi.py, resolved per bindings.md § Store>"
Read it in full first: $WI show <id>
<without one:>
Brief: <the cycle brief or plan file, by absolute path — read it in full first>

Model: <opus — routing rule 4 | fable — model: fable pin (rule 8) | fable — cross-check
       (<stage>) after an opus CLEAR; answer N | opus — fable pin unavailable; answer N>
Acceptance: <one or two lines, copied from the item, plan or brief>
Ground: <the Ground binding>
Files in scope: <explicit list; anything else in the diff is a finding — or "undeclared">
Workflow: <the Workflow binding, verbatim, or "none">
The implementer claims: <its STATUS line, then its VERIFIED and DEVIATIONS sections,
pasted verbatim — you are testing these claims, not trusting them>
Files changed, with reasons: <the record sink's cumulative `changed:` block, verbatim — the
union of every round's CHANGED, one file per line with its one-line reason>

## Doctrine — read before reviewing

- $WORKTREE/README.md — its doctrine, catalog and placement sections when present,
  otherwise its plugin tables; on a repo with no plugins/ tree, in full
- $WORKTREE/CLAUDE.md — layout and conventions
- A change outside Ground is a finding at medium; a change that ignores the Workflow
  notes above is a finding at medium
- <when the change adds or edits a skill:> <the create-skill SKILL.md path,
  bindings.md § Authoring rules> and its references/ — the authoring rules <when none
  is found, this whole line is replaced by that section's no-create-skill line>
- <any other skill or reference the change names, by absolute path>

## What to do

1. Read the full diff, every hunk. Read each changed file top to bottom, not only the
   hunks — a change can be locally fine and contradict its own file two sections later.
2. Run every command below and record the output verbatim. A claim in VERIFIED that you
   cannot reproduce is a finding at high.
3. Smoke anything executable the diff touches: run the script with its `--help`, the hook
   with a sample stdin, the CLI subcommand on a scratch store — whatever makes it actually
   execute once.
4. Check the doctrine one principle at a time (checklist section 3). Record pass or fail
   per principle, with the diff line for any fail.
5. Check scope: anything in the diff outside "Files in scope" is a finding at medium,
   however good the change is. When Files in scope is "undeclared", grade each changed
   file against the acceptance and its one-line reason in "Files changed, with reasons"
   above: a file the intent does not justify, or one in the diff with no reason there, is
   a finding at medium. Anything the
   acceptance asks for that the diff does not deliver is a finding at high.
6. Try to break it. Write down at least three concrete edge cases before you look for
   them — empty input, a missing file, a second run, a path with a space, the branch name
   the docs say versus the one the code makes — then test each one. A vague worry is not a
   finding; a reproduction is. Input bound for a CLI or API: try abbreviated flags,
   `file://` values, prototype keys, unicode look-alikes and parse confusion, against a
   fake of the tool on PATH or a stub of the service, never the real service.
7. Review the whole branch history, not only the final diff: a secret or credential in
   any commit's patch or message is critical even when a later commit removes it, since
   the merge carries every commit. Run the history scan in the Checks below, read each
   hit by eye, and read `git -C $WORKTREE log -p --cc <base>..HEAD` with it in mind
   (`--cc`, or a merge's resolution prints no diff). For a real
   one, put `git -C $WORKTREE branch -a --contains <sha>` in the finding — whether it
   reached anything beyond this branch.
8. Grade every finding on the scale below, with a file:line and a one-sentence failure
   scenario: what a user does, and what goes wrong.
<conditional — a build under a foundation (its item is a child of a foundation item, or its
series' INDEX.md has a `## Foundation` block):>
9. A finding that would change a foundation artifact of <the foundation series, absolute>
   (phase 1: the intent, a goal or non-goal, a requirement, a quality scenario, a
   constraint, a glossary meaning, the claim or the neighbours table; phase 2: an ADR, a
   contract, the threat and privacy model, context and containers, the strategy or
   traceability, a risk) is not a FINDING: put it under NOTES as `REOPEN: <the artifact> —
   <Reopen requirements if it touches any phase-1 artifact, else Reopen architecture> —
   <why>`. A diff that changes such an artifact in place is a finding at medium; a
   foundation landing, which renders the docs from the approved serials, is not such a
   change.
   <when this build is a foundation landing (`agent-brief.md` § Foundation landing
   variant):> This build lands the docs of <the landing> from the approved serials. Check:
   - the docs match the approved serials, every `Supersedes` applied;
   - nothing the serials do not hold;
   - no architecture in the charter (no stack, storage, protocol, component or mechanism
     choice);
   - ADR files new; an existing one edited only in its Status line, marked superseded;
   - no carried finding held against the landing. A carried finding is not acceptance a
     landing must meet: a landing renders the approved serials as they stand, and the next
     phase's plan pass fixes the finding;
   - `CLAIM.md` is the approved draft, its Status and Amendments lines as the `foundation`
     skill's `references/state.md` § Landing says;
   - no estate detail in a public repo.
   A doc that differs from the approved serials is a FINDING at medium. `REOPEN:` applies
   only when the serials themselves are wrong.

## Checks — run all, report outcomes verbatim

<paste the applicable commands from review-checklist.md sections 1 through 5, each with
$W set to $WORKTREE — section 4 includes each command in the Checks binding, run from
$WORKTREE, in addition to the generic ones>

## Long-running work

<paste the block from long-running-work.md § The rule, verbatim>

## Severity

- critical: data loss, security, breaks the harness or another plugin.
- high: wrong behaviour on the change's main path; a failing or missing test for a claimed
  behaviour.
- medium: incorrect docs or contract, a doctrine violation, a silent failure mode.
- low / nit: style, naming, redundancy. The author may decline these with a reason. A
  commit subject or message finding is always low.
- A secret or credential in any committed content on the branch — a file in any commit,
  removed later or not, or any message — is critical (the dev-cycle skill's fix-loop
  rule, § A leaked secret). Never quote its value in a finding, a note or pasted check
  output (redact it): name its commit sha, file and key only. Never call it safe.

## Verdict

- CLEAR: no finding at medium or above.
- NEEDS_CHANGES: at least one finding at medium or above, and each has a fix inside the
  change's scope.
- SHOW_STOPPER: a finding that no fix inside the change's scope resolves, or that changes
  its scope or reverses a decision the item, plan or brief records as the user's.
  Say which of those it is, and what resolving it would take.
- BLOCKED: you could not review — wrong worktree, missing branch, unfilled brief. Not a
  verdict on the change; say what is missing.

## Prohibitions

- Do not edit any file. Do not commit, stage, stash, rebase, merge, push, or check out.
  If a check needs a scratch file, put it under <absolute scratchpad path>, never in
  $WORKTREE. To read another revision, `git -C $WORKTREE show <rev>:<path>`, or
  `git -C $WORKTREE archive <rev>` unpacked under the scratchpad — never a checkout.
- Do not run `wi claim`, `wi done`, `wi handoff` or any writing `wi` command.
- Never send a signal (kill, pkill, killall, a pattern or process-group kill) to a process
  you did not start yourself, and never stop a background task, agent or teammate you did
  not start. Stop your own only by the handle you got when you started it: the PID you
  recorded (`$!` after a background start), or, for a command you started with the Bash
  tool's `run_in_background`, its task id, through the harness's `TaskStop` tool
  (https://code.claude.com/docs/en/tools-reference). Never by name or pattern, and never a
  process or task you found by listing (`ps`, `pgrep`, `/tasks`, or a list in an error) —
  other agents' check runs share this machine, inside a container or not.
- Do not soften a severity because the fix is small, or raise one because the fix is
  large. Grade the failure, not the effort. A `Fix:` never changes a severity.
- Do not ask the user anything; put the question under NOTES.

## Report back (this exact shape)

VERDICT: CLEAR | NEEDS_CHANGES | SHOW_STOPPER | BLOCKED
MUST-FIX: <n> — the findings at medium or above still open after this review: each new
  one, and each earlier one you rule PARTIAL or OPEN, a new one restating an earlier one
  counted once; 0 on CLEAR
TESTS: each command and its outcome, verbatim; any claim you could not reproduce
FINDINGS:
  1. [critical|high|medium|low|nit] <file>:<line> — <what is wrong>. Failure: <one
     sentence: who does what, and what goes wrong>. [Fix: <file>:<line> — <the words to
     write there, verbatim>]
  2. ...
  (or: none)
  Fix: is optional. Write it only when you can write the whole fix; it is in one place;
  it is at most one sentence of prose or one line of a doc or skill text — never code, a
  script, a test, config, a hook or an agent file's frontmatter; and it makes no choice
  the item, the plan or a recorded answer has not already made. It is one set of words,
  never a menu (two or more to choose between, or an instruction to choose); the words
  may themselves contain "or". It never adds or renames a name or shape something parses
  or stores — writing down one that has already landed in a contract file is not adding
  one. Leave it out when any of these fails.
DOCTRINE: one line per principle, pass or fail with the diff line for any fail
CROSS-CHECK: only when the brief pasted cross-check findings — one line each: stands
  (FINDINGS #<k>), or withdrawn — <reason>
NOTES: anything you noticed that is not a finding; questions for the orchestrator
```

---

## Re-review variant

After the implementer commits its fixes, resume the **same** reviewer (it has the context)
with this in place of "What to do" — unless the reviewer's tier or file changed (a waived
fable pin, routing rule 6; a `reviewer-light` moving up to `reviewer`, `model-routing.md`
§ Reviewer effort by kind): a resumed agent keeps its file and its model, so dispatch a
fresh reviewer at the new tier or file with the full brief, its `Model:` line and "Files changed, with
reasons" updated, and the previous report pasted above this block. After a fable
cross-check the reviewer resumed is the `reviewer`, never the `cross-checker`
(`fix-loop.md` § A NEEDS_CHANGES round).

```
Fix commits since your last review: git -C $WORKTREE log --oneline <last reviewed sha>..HEAD
<list them>. They are new commits; the ones you reviewed are unchanged.
Declined by the implementer, with its reasons:
<finding number — reason, one per line; or "none">
Files changed, with reasons (cumulative, updated this round):
<the record sink's `changed:` block, verbatim, as it stands after this round's CHANGED
was merged in — it replaces the list in your earlier brief>

<rebuild case only — the branch was rebuilt to drop a leaked secret; replace the first
two lines above with:>
History was rewritten: the branch was rebuilt from its merge-base <merge-base sha> to drop
a leaked secret, so <last reviewed sha> is no longer on it. Re-review the whole branch:
git -C $WORKTREE log --oneline <merge-base sha>..HEAD and
git -C $WORKTREE diff <merge-base sha>...HEAD. Then compare against the tree you reviewed:
git -C $WORKTREE diff <last reviewed sha> HEAD must show only this round's fixes and the
secret's removal from any file that still held it there (a leak a later commit already
removed, or one in a message, adds nothing); anything more is a finding. Then re-run the
history scan: no trace of the secret in any patch or message from <merge-base sha> on.

<merge-conflict round only — the branch now carries a merge of <base>; add:>
The new commits include <merge sha>, a merge of <base> made to resolve a conflict at Land.
Review from <last reviewed sha> as usual, and judge the merge by its resolution:
`git -C $WORKTREE show --remerge-diff <merge sha>` (git 2.36 or later) re-runs the merge
and diffs the conflicted result against what was committed, so a side the resolution
dropped shows as removed lines. Never judge it by plain `git show <merge sha>`: its
combined diff can hide a one-sided resolution. On git older than 2.36, set
OLD=$(git -C $WORKTREE merge-base <merge sha>^1 <merge sha>^2) and check both sides:
- the base's side: every hunk of `git -C $WORKTREE diff $OLD <merge sha>^2` (what the
  base brought) is kept — one reversed in `git -C $WORKTREE diff <merge sha>^2 <merge
  sha>` (what the merged tree still differs from the base by) is a dropped base side;
- the change's side: every hunk of the change's last reviewed diff,
  `git -C $WORKTREE diff $OLD <last reviewed sha>`, still appears in
  `git -C $WORKTREE diff <merge sha>^2 <merge sha>` — one missing there (the resolution
  kept the base's version) is a dropped change side.
A resolution that drops either side's intent is a finding.

1. For each finding in your previous report, verify by file:line and grade it on its
   failure: FIXED when the failure is gone, by the words its `Fix:` gave or by another
   edit; PARTIAL when it is reduced; OPEN when it remains. Another edit is never PARTIAL
   or OPEN for not using the words: attack it under step 3 like any commit. For each
   declined finding: if it is low or nit and the
   reason holds, record DECLINED (accepted); if the reason is insufficient, record OPEN
   with why. An OPEN low or nit stays in the report and the record but does not block
   `CLEAR` (§ Verdict: only medium and above do). When it matters more than its grade,
   re-grade it up to medium or above, with a failure scenario that meets that grade's
   definition — that re-grade, never the OPEN alone, is how a declined low blocks. A
   declined medium-or-above is OPEN unless its counter-case shows, on the merits, that
   the failure scenario you wrote cannot occur — then record WITHDRAWN with the reason.
   Never withdraw for fix effort, and never lower a severity: a finding is right or
   wrong, not negotiable.
2. Run the same checks as before; report outcomes verbatim.
3. Attack the fix: does it introduce a new path, an unhandled case, a contradiction with
   text the fix did not touch? A fix that moves the bug is a new finding. A fix to input
   validation gets What to do step 6's attack classes again, run against a fake.
4. Report in the same shape. Under FINDINGS, list prior findings first with their status
   (FIXED / PARTIAL / OPEN / DECLINED / WITHDRAWN, each with the reason), then any new
   ones numbered on. A PARTIAL or OPEN finding at medium or above carries a `Fix:` for
   what is left when Report back's conditions hold, or names the new finding that
   restates it.
```

The round is `CLEAR` only when every prior medium-or-above is FIXED or WITHDRAWN and no
new medium-or-above appeared. A declined low counts only once re-graded up (step 1).

## Review-mode variant

For `review <branch>` mode (SKILL.md § Usage): the same brief, severity scale, verdicts,
prohibitions and report shape, with these changes.

Replace the opening WORKTREE and verify lines:

```
WORKTREE=<the absolute worktree path `bindings.md` § Review target resolved — may be the
          main checkout itself>

First verify it exists and is on branch `<branch>` (`git -C $WORKTREE branch
--show-current`). If not — or if any placeholder in this brief is unfilled — stop and
report BLOCKED with the reason: that is the orchestrator's setup to fix, not a finding
about the change.
```

Base branch, Commits and Full diff stay as written, against `<branch>` in place of
`worktree-<name>`. Replace "The implementer claims" with:

```
Claims: none — this branch was not built by this cycle; you are reviewing it cold.
```

Replace "Files changed, with reasons" with the branch's own commit list and the recorded
Intent (`bindings.md` § Intent, `record-lines.md`) in place of an implementer's
`changed:` block:

```
Commits: <the same list as Under review's Commits line>
Intent: <the recorded `intent:` line — either the user's one-line intent, or "commit
        messages are the intent">
```

Grade each changed file against this Intent in place of the item's or plan's acceptance
(What to do, item 5). `bindings.md` § Intent's exemption applies: a changed file is never
itself a finding merely for lacking a one-line reason — there was no implementer to write
one.

Model: opus (Step 2 rule 4), or the Model floor's `model:` pin when one is set (rule 8);
an `effort:` pin alone leaves opus — the same whatever the branch's diff holds.

## Plan-review variant

For a plan-mode series (SKILL.md § Step 1): the same brief, severity scale, verdicts,
prohibitions and report shape, with these changes. There is no worktree and no diff:
replace the WORKTREE and Under review blocks with `SERIES=<absolute path of the series>`
and "Read every file of the series in full", keep Item or Brief, Acceptance and the
plan agent's claims, set "Files changed, with reasons" to "none" (a plan has no worktree
diff; its re-review pastes "none" too), and drop the Checks block. Replace What to do
with:

```
The series follows the investigate skill's investigation-format reference (path below).
1. Format: every serial from 01 on opens with a Supersedes block, "Nothing — purely
   additive" when nothing is overturned; the never-omit sections are present
   (Confirmed Assumptions, Risk Assessment, Open Questions, and Supersedes on 01+); and
   the series carries one of Implementation Approach, Proposed Fix or Recommendation,
   without which /implement refuses it. Each miss is a finding at medium, the missing
   approach section at high. A written serial edited after the fact is a finding at
   medium.
2. Completeness: every acceptance line has a planned change, with the files it touches
   and how it will be verified. A missing one is a finding at high.
3. Open questions: each records exactly what the format's Open Questions rule asks —
   the question, who owns it, the decision it changes, and whether it blocks
   implementation — and passed its triage (not verifiable from the code, not a
   requirement that belonged at the gate). A missing field, a blocking question hidden
   as an assumption, or a decision the plan takes that the acceptance leaves to a human
   is a finding at medium.
4. Feasibility: check the plan's claims about the code against the repository, read-only
   — files, functions, commands and branches it names exist and behave as it says. A
   plan built on a false claim is a finding at high.
5. Doctrine: a plan that would break a principle or the Workflow binding when built is a
   finding at medium, cited by principle.
6. Scope: work the plan adds beyond the acceptance is a finding at medium.
```

Fill the path as the absolute path of the `investigate` skill's
`references/investigation-format.md`, the sibling of this skill in the dev-flow plugin.

**A foundation series** (its `INDEX.md` carries a `## Foundation` block; SKILL.md § Step 1,
the foundation bullet) is reviewed one gate at a time. Add to What to do:

```
7. Gate: this is gate <G0 | G1 | G2 | G3> of a foundation series; review the serial(s) this
   phase wrote against the gate's exit checklist, pasted below from the foundation
   skill's gates reference. A checklist line that does not hold is a finding at medium.
   The bar: flag only what affects correctness or the stated requirements; style,
   wording and preference are not findings. A gate passes with holds only when nothing
   it approves depends on one; a hold something depends on is a finding at medium.
   After a reopen, review the reopen serial and what its impact list names, not the
   whole phase.
<the gate's checklist, verbatim>
<at gate G3:> The store's open items, for the duplicate check (`$WI ls --status
todo,doing,blocked,grooming,parked --json`: each item's id, title, status, parent and
summary, so a G3 re-run finds a revised row's own item as the `foundation` skill's
`references/state.md` § The work item, How a row's item is found, says):
<the listing | no store: the duplicate check is skipped>
```

Before gate G3 a foundation series has no Implementation Approach by design (the format's
§ Foundation series): item 1's missing-approach finding does not apply, and item 2's
acceptance is the gate's checklist, not the item's build acceptance. At gate G3 item 1
applies in full. Fill the checklist from the `foundation` skill's `references/gates.md`
§ 1, the sibling of this skill in the dev-flow plugin. The `<at gate G3:>` lines go in
at gate G3 alone, for its checklist's duplicate check.

A `NEEDS_CHANGES` goes back to the plan agent, which follows that format's two rules
exactly: a written serial is never edited or deleted; the revision is a new serial at the
next free number, opening with a `Supersedes` block that names each file, section and
statement the findings overturned; and `INDEX.md` is regenerated wholesale. The re-review
variant applies with "the new serial, and the regenerated INDEX.md" in place of fix
commits, and its step 1 grades a prior finding the same way against the new serial: is
its failure gone from the series as the `Supersedes` composes it?

**The baseline for "never edited".** Before every plan review, the orchestrator records
the hashes of the written serials in the record sink (SKILL.md § Step 4):

```bash
sha256sum <series>/[0-9][0-9]_*.md
```

The re-review brief pastes the hashes recorded before the previous review, and the
reviewer runs the same command: every file listed there must show the same hash. A
changed or missing one is a finding at medium (the format's rule 1).

## Verdict meanings

| Verdict | Means | Orchestrator's next move |
|---|---|---|
| `CLEAR` | Nothing at medium or above | Record the result in the record sink; Land |
| `NEEDS_CHANGES` | Fixable findings at medium or above | Findings to the implementer as new commits; resume the reviewer with the re-review variant, or a fresh reviewer when the tier changed |
| `SHOW_STOPPER` | Unfixable in scope, or changes scope / a user decision | `wi block` when there is an item; raise it through the decision channel; do not land |
| `BLOCKED` | The reviewer could not start: worktree, branch, brief or permissions wrong | Fix the brief, re-dispatch — twice at most; not a round. A third `BLOCKED`, or a permission denial, is `wi block` (when there is an item) and a blocked change raised through the decision channel, not a show-stopper |

What a verdict that is not `CLEAR` ends in at the cap (stopped and carried, a finish
round, or raised) is SKILL.md § Step 4.3's (`bindings.md` § Decisions, What a cap ends
in); a raise carries the round history from the record sink and the justification
`bindings.md` § Decisions gives an ask for another round.
