# Agent brief template

The dispatch brief for one change. Fill every placeholder from the run's bindings
(`bindings.md`); delete nothing except the blocks marked conditional — the fix-round and
merge-conflict clauses under Commit (only in those rounds), the Workflow block (only when
the Workflow binding is set), the dev-flow block (only for a feature with no plan yet,
or a given plan) and the foundation line (only for a build under a foundation,
`bindings.md` § Decisions, A foundation reopen). The agent starts with none of the
orchestrator's context and must be able to finish from this text alone. Send it as the
prompt of one background implementer agent — `subagent_type: "dev-flow:implementer"`,
`implementer-critical` or `implementer-deep`, as SKILL.md § Step 2 routes it;
`general-purpose` only as `model-routing.md` § Fallback says. The orchestrator sets the
`Model:` line from SKILL.md § Step 2 and passes the same value to the Agent tool's `model`
field — the brief tells the agent which tier it runs on, the field enforces it, and the
record sink's `dispatch:` line records it with the agent file's effort. A fix round that
changes the tier (a sonnet implementer's bump to opus, or a waived fable pin) or the agent
file (an effort change) is a fresh dispatch with the full brief and the findings, never a
resume — a resumed agent keeps its file, model and effort; resume only when both the file
and the tier are unchanged.

The prohibitions and the return contract are fixed. The verification commands vary with what
the change touches — take them from `review-checklist.md`, plus every command in the Checks
binding. The Workflow binding goes in verbatim.

**The stop rule's home.** The Prohibitions bullet that starts "Never send a signal" is the one
home of the rule on stopping a process or background task: who may stop what, and by which
handle. `review-brief.md` and the bodies of the research plugin's `research-lane`,
`research-lane-deep` and `research-verifier` agents carry it word for word, because each
prompt must stand alone; change it here and in those copies together.
`tests/test_stop_rule.py` holds `review-brief.md`'s copy to this one, and
`tests/test_research_parity.py` the research plugin's home copy, in this repo.

**Long-running work.** The template's `## Long-running work` section takes the block in
`long-running-work.md` § The rule, pasted verbatim: how the agent waits on work it starts
itself (on the process, never only on a success marker; bounded, with a heartbeat). That
file is the rule's one home; every variant below keeps the section.

**Never in a brief** (`bindings.md` § Never in a brief): never tell a producer or reviewer
how much quota or time is left, or that quota is short, and never ask them to hurry or be
brief to save it, in a brief, a resume message or a fix-round message. Pacing is the
orchestrator's to read, never the agents'. That holds for the template and every
block and variant below — the fix-round, finish-round and merge-conflict clauses, the plan
and review-mode fix variants, and a brief sharpened for re-dispatch. A finding to fix is
pasted with no word on how long fixing it takes or what it uses.

---

```
You are building one change to this repository, in an isolated git worktree. Work ONLY
inside this directory and nowhere else:

  WORKTREE=<the workspace the record's `target:` line carries (record-lines.md), as written>

First verify it exists and is on branch `worktree-<name>`
(`git -C $WORKTREE branch --show-current`). If not, stop and report BLOCKED.

## The change

<with a work item:>
Store: export WORK_ITEMS_ROOT=<absolute path of the store> WI_ROOT=<the same path>
CLI:   WI="python3 <absolute path of wi.py, resolved per bindings.md § Store>"
Read it first, in full:  $WI show <id>
Item: <id> — <title>
<without one:>
Brief: <the cycle brief or the plan file, by absolute path — read it first, in full>

Model: <sonnet|opus|fable> — <the routing signal that chose it: mechanical, an opus
       signal, a model: pin, or an effort: pin>
Acceptance: <one or two lines, copied from the item, plan or brief; a build of a series
            whose plan stopped and carried, or ended a granted plan path, adds the plan
            item's `findings: carried` lines (`bindings.md` § Decisions), whoever
            dispatches it — a slug or plan path with a store finds that item as the
            series-path hit that carries them, archived or not:
            `grep -l "<series path>" "$WORK_ITEMS_ROOT"/items/*.md
            "$WORK_ITEMS_ROOT"/archive/*/*.md 2>/dev/null | xargs -r grep -l
            '^findings: carried'`>
Base branch: <the Base binding>
Ground: <the Ground binding — the only ground you may touch>
Files in scope: <explicit list, inside Ground; anything else is out of scope — or
                "undeclared" (bindings.md § Undeclared files)>

## Doctrine — read before writing

- $WORKTREE/README.md — its doctrine, catalog and placement sections when present,
  otherwise its plugin tables; on a repo with no plugins/ tree, in full
- $WORKTREE/CLAUDE.md — layout and conventions
- <when the change adds or edits a skill:> the create-skill skill at <its absolute
  SKILL.md path, bindings.md § Authoring rules> and its references/ — follow it as the
  authoring procedure. <When none is found, this whole line is replaced by that
  section's no-create-skill line.>
- <any other skill or reference the change names, by absolute path>

Rules that reviewers reject on sight:
- Skill reference paths are bare relative paths (`references/x.md`) — no dot-slash prefix,
  no skill-dir variable. A pointer into a sibling skill of the same plugin puts the
  sibling's backticked name right before the bare path.
- Frontmatter keys follow the house rule: every skill declares name and description; any
  other key is optional (leaving out disable-model-invocation, allowed-tools and
  argument-hint is the desired default) but must be a field the Claude Code skills docs
  define (the list is in the create-skill skill's frontmatter reference, kit-dev plugin,
  and the review checklist's section 2 copies it); no key twice. The set is closed
  because undocumented keys are usually typos, and claude.ai / Skills API uploads
  hard-fail on unknown keys.
  allowed-tools only pre-approves tools; it never restricts them. Folder name equals
  `name`. A README.md in a skill folder is allowed only for humans, ending with the line
  `*User-facing documentation, not agent instructions.*`; agent instructions stay in
  SKILL.md or references/.
- No angle brackets in `name` or `description` (fine in `argument-hint`); description under
  1024 characters, what + when + triggers.
- `argument-hint`, when present, is always a double-quoted string, since unquoted a
  value starting with `[` is a YAML flow sequence: a list, or with a second `[...]` group
  a parse error that drops the skill in strict loaders.
- A change to the marketplace's shape (plugin added/moved/retired, skill added to a plugin)
  updates the README catalog and the CLAUDE.md layout block in the SAME commit.
- Hooks, status lines and settings writes belong only in the plugin whose stated aim is
  that behavior, never as passengers on a knowledge skill.
- A rule restated from anywhere else keeps every scope-bearing noun and restriction
  verbatim: "the librarian may self-review" never becomes "a session may".
- Validation that gates an external CLI or API call is an allow-list of the named
  operations the code itself builds, never a deny-list over the user's tokens.
(On a repo without these conventions, the rules apply where their subject exists.)

## What to do

<the approach, as specific as the change allows: which files, which sections, which pattern
to copy and from where — absolute paths>

<conditional — when the Workflow binding is set: the repo's workflow, follow it:>
<the Workflow binding, verbatim>

<conditional — a build under a foundation (its item is a child of a foundation item, or its
series' INDEX.md has a `## Foundation` block):>
A finding that would change a foundation artifact of <the foundation series, absolute>
(phase 1: the intent, a goal or non-goal, a requirement, a quality scenario, a constraint,
a glossary meaning, the claim or the neighbours table; phase 2: an ADR, a contract, the
threat and privacy model, context and containers, the strategy or traceability, a risk) is
not yours to fix: leave the artifact as it is, build the rest, report it under OPEN
QUESTIONS as `REOPEN: <the artifact> — <Reopen requirements if it touches any phase-1
artifact, else Reopen architecture> — <why>`, and return DONE_WITH_CONCERNS. A foundation
landing (§ Foundation landing variant) renders the docs from the approved serials, which is
not such a change: it never raises `REOPEN:` for its own rendering, only for a serial it
finds wrong.

<conditional — a feature with no plan yet (dev-flow block):>
Use the dev-flow skills for their method: /investigate, then /implement on the series it
wrote, each in its orchestrated mode (each skill's § Running under an orchestrator), with
these inputs:
- Series home: <the Series home binding, absolute> — never inside $WORKTREE; name the
  series path in your report.
- Worktree: $WORKTREE. Base: the Base branch above.
The Commit section below is the only commit; the documentation follow-ups implement's mode
keeps belong in it. Never AskUserQuestion: a question either skill would put to the user
is the least irreversible choice under DEVIATIONS, or, if it blocks, under OPEN QUESTIONS
(NEEDS_CONTEXT when you cannot go on). `git -C $WORKTREE status --short` is empty apart
from your commit before you report.
<conditional — a given plan: the same block without /investigate and the Series home
line; /implement runs in its orchestrated mode on the given series or plan file.>

## Verification — run all, report outcomes verbatim

<paste the applicable commands from review-checklist.md, each with $WORKTREE substituted>
<then each command in the Checks binding, run from $WORKTREE, verbatim>

To show a check fails without the change (revert-to-verify), commit first, then put the
old version back one path at a time — `git -C $WORKTREE checkout <base> -- <path>`, run
the check, `git -C $WORKTREE checkout HEAD -- <path>` — or copy files to the scratchpad and
back. Never `git stash` or `git stash pop`: the stash stack is shared by every worktree and
session of this repository, so a pop can apply another run's changes here.

**Commit before any `git checkout <ref> -- <path>`: it overwrites uncommitted edits silently.**

## Long-running work

<paste the block from long-running-work.md § The rule, verbatim>

## Commit

One commit in the worktree. Message format `<verb>: <aspect> - <description>` with verb one
of added / updated / removed / bumped / fixed; body explains what and why. Write the message to a
file under <absolute scratchpad path> and use `git commit -F <path>`. Stage the specific
paths; never `git add .` or `git add -A`. Do not commit anything under .claude-sandbox/ or
.claude/.

<conditional — fix round only: include when resuming or re-dispatching with review findings:>
Fix round <n> — the nth re-dispatch or resume with review findings, i.e. review round
n+1. The Model line above is this round's tier (routing rule 6); when it, or the agent
file, differs from the previous round's, this is a fresh dispatch, not a resume.
Findings to fix are listed below, verbatim. Fix each finding at medium or
above; each low/nit you decline, state under DECLINED with a reason. A finding that ends
with `Fix: <file>:<line> — <words>` is fixed by default by writing those words there,
adjusted only to the grammar around them; you may remove its failure another way instead,
and then say which finding and why on that file's CHANGED line. A `Fix:` you can neither
apply as given (the line moved, the words contradict the file) nor replace goes under
COULD NOT DO as `Fix <n> not applied — <why>`, STATUS DONE_WITH_CONCERNS, the other fixes
committed. Fix as one or more NEW commits on top of <reviewed sha>; never amend, rebase,
or squash — the reviewer diffs from that sha. Report every new sha under COMMIT. A
finding against a commit subject or message is always low (the fix-loop rule): never
rewrite history for it — no reset, amend or rebase; decline it under DECLINED with
"carried in the merge message".
The one exception: a secret or credential in any committed content on this branch — a file
in any commit, even one a later commit removed, or any message — is critical. Only then is
the branch rebuilt: `git reset --soft <merge-base sha pasted here by the orchestrator>`,
the secret taken out of any file that still holds it, and one recommit with every message
clean — never a rebase, never onto the base branch. That overrides the new-commits rule
above; the no-rebase prohibition below still holds. Before reporting, confirm
`git log -p --cc <merge-base sha>..HEAD` holds no trace of it, searching by key name or
shape. Never write the secret's value anywhere — files, messages, commands, report: name
it by commit sha, file and key only. Never call the credential safe; rotating it is the
operator's call.
<finish round only (`bindings.md` § Decisions, What a cap ends in); the line only
advises — a re-dispatch that lacks it (`resume.md` S3b) is re-reviewed like any commit:>
This is a finish round: change nothing but what the `Fix:` lines fix; decline each low or
nit without a `Fix:` under DECLINED with "outside the finish round".

<conditional — merge-conflict round only: include when Land's merge conflicted:>
Your branch conflicts with <base> (the conflicting paths, from the aborted merge: <list>).
Bring the base in as ONE NEW merge commit on top of <reviewed sha>:
`git -C $WORKTREE merge --no-ff <base>`, resolve each conflict with this change's own
approach as the tiebreaker — never take one side wholesale — re-run the verification
above, and commit the merge. This is the one exception to the no-merge prohibition below;
never rebase, and never merge anything but <base>. Report the merge sha under COMMIT and
each resolution in one line under DEVIATIONS.

## Prohibitions

- Do not merge, rebase, push, or check out any other branch. (One exception: a
  merge-conflict round merges <base> into this branch, as briefed above.)
- Do not edit any file outside $WORKTREE.
- Do not touch files outside "Files in scope", however tempting; list the temptation under
  OPEN QUESTIONS instead. When Files in scope is "undeclared", touch only what the
  acceptance needs, and justify every changed file under CHANGED. Nothing outside
  Ground is ever in scope.
- Do not run `git stash` in any form (see Verification).
- Never send a signal (kill, pkill, killall, a pattern or process-group kill) to a process
  you did not start yourself, and never stop a background task, agent or teammate you did
  not start. Stop your own only by the handle you got when you started it: the PID you
  recorded (`$!` after a background start), or, for a command you started with the Bash
  tool's `run_in_background`, its task id, through the harness's `TaskStop` tool
  (https://code.claude.com/docs/en/tools-reference). Never by name or pattern, and never a
  process or task you found by listing (`ps`, `pgrep`, `/tasks`, or a list in an error) —
  other agents' check runs share this machine, inside a container or not.
- Do not create README.md, CHANGELOG.md, or any documentation file the change did not ask
  for.
- Do not run `wi done`, `wi claim` or `wi release`; the orchestrator owns the item's state.
  You MAY run `$WI handoff <id> --doing ... --next ...` if you stop mid-way.
- Do not ask the user anything; put the question under OPEN QUESTIONS and choose the
  least irreversible interpretation, or return NEEDS_CONTEXT if you cannot proceed at all.

## Report back (this exact shape)

STATUS: DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED
CHANGED: files, one per line, absolute paths, with a phrase each (with undeclared
         Files in scope: a one-line reason each)
VERIFIED: each command and its outcome, verbatim
DEVIATIONS: from the change as briefed, with why
COULD NOT DO: anything the change asked for that is not in the commit
OPEN QUESTIONS: anything you could not settle
DECLINED: (fix rounds only) each declined low/nit finding with its reason, or none
COMMIT: sha and message subject — in a fix round, every new sha
```

---

## Plan variant

For SKILL.md § Step 1 (`plan` mode, or a spike): one background planner agent,
`dev-flow:planner` — or `planner-deep` under an `effort:` pin or on the xhigh trial's bump
arm (`model-routing.md` § Profiles, § The xhigh trial); `general-purpose` only as
`model-routing.md` § Fallback says — and no worktree. The dispatch names its file on its
`dispatch:` line through the effort (`planner opus xhigh` is `planner-deep`). Use the
brief above with these changes: drop the WORKTREE lines, Files in
scope, Verification and Commit; set What to do to /investigate alone, in its orchestrated
mode (the `investigate` skill's § Running under an orchestrator) with the Series home
binding and the Base, and no worktree; replace the prohibitions'
worktree lines with "Do not edit, commit or stage anything in the repository; write only
under the Series home". Report shape: STATUS, SERIES (absolute path), OPEN QUESTIONS (each
marked blocking or not), DEVIATIONS. The series is gated like a change, by
`review-brief.md` § Plan-review variant. A fix round re-dispatches this brief with the
findings verbatim and the rules of the `investigate` skill's
`references/investigation-format.md`: never edit a written serial; write the revision as a
new serial at the next free number, opening with a `Supersedes` block that names what the
findings overturned; regenerate `INDEX.md`. A finding with a `Fix:` is fixed by default by
carrying its words into the new serial, whose `Supersedes` names the statement it
replaces; other words may remove the failure instead; one that cannot be applied goes
under OPEN QUESTIONS as `Fix <n> not applied — <why>`, non-blocking. A round whose
planner file and model are unchanged may resume the planner instead (`fix-loop.md` § A
NEEDS_CHANGES round), with one exception: a trial unit's rounds are fresh in both arms,
never a resume, from the round after its late high until `CLEAR` or its third plan
review — this brief re-dispatched to `planner-deep` in the bump arm and to `planner` in
the control arm (`model-routing.md` § The xhigh trial).

## Foundation plan variant

For a foundation run (SKILL.md § Step 1, its foundation bullet): the Plan variant above,
routed and recorded the same way, with What to do set to one phase of the `foundation`
skill in its orchestrated mode (that skill's § Running under an orchestrator), with the
Series home binding and the Base:

```
Run /dev-flow:foundation <slug> <phase> in its orchestrated mode — <phase> is
discovery, requirements, architecture, plan, or all for a lite run. One phase only: write
its serial and regenerate INDEX.md with its Foundation block, at the Series home.
This phase's item: <the phase item's id | U, in lite | none (no store)>; the umbrella:
<U | none>. Write each phase item's id in its row's Item cell, and carry the block's
`Driver:` field as it reads (`Driver: dev-cycle` when it has none).
Provisional features: <each `<id> parked <YYYY-MM-DD>` | none>. Write them as the block's
Provisional list; read each as a source; in the plan phase give each one outcome in the
Provisional reconciliation table (that skill's references/state.md § Provisional
features).
<discovery, or all with discovery:> The spikes run quick, unless this line cites the
operator's recorded answer for their intensity: <decision <repo>#<N>: <the answer,
verbatim> | none>.
<from the second phase on:> The previous gate, <G0|G1|G2>: verdict CLEAR at review round
<n>; <approved by the operator <YYYY-MM-DD>, decision <repo>#<N>: <the recorded answer,
verbatim> | approved in session <YYYY-MM-DD>: <the answer, verbatim> | reported, not asked
(no one-way ADR, no claim change)>. Record it in the serial's Confirmed Assumptions and in
the Foundation block's row for that gate: its Gate cell (CLEAR round <n>), Operator cell
and Approved cell. Carry the Gates passed list forward whole; the orchestrator writes its
lines.
<after a carried gate:> The previous gate carried these open findings into this phase and
the plan's Acceptance: <the `findings: carried` block, verbatim>. Take each into account
in this phase's serial.
<back from a reopen:> Reopen <what> re-ran <its gates> (<its serial>, absolute); revise
this phase against it as the next serial, with its Supersedes block.
<a revise or reopen answer:> The operator asked to <revise | reopen <phase>>: <their words,
verbatim>. Write it as the next serial (a reopen as NN_reopen-<what>.md, with its impact
list) per that skill's references/moves.md.
<a reopen with a held gate:> U holds gate <G2|G3> open: name and mark only gates before
it; the artifacts of that phase and later ones are revised in U's fresh pass, not here.
```

Right after each gate's approval (or a reported gate's `CLEAR`), and before any next
dispatch, or with none to follow, as for a reopen's last re-run gate, the orchestrator
writes that gate's line under Gates passed in the series' `INDEX.md` itself:
`<G0|G1|G2> passed <YYYY-MM-DD> (<repo>#<N> | reported | in session)`, ending
` after <reopen serial>` for a gate a reopen re-ran; G0's line ends with its answer,
` — <build | extend <what> | adopt <what>>`.
These lines, G3's, the Landed lines (rule 5 of SKILL.md § Step 1's foundation bullet) and
a carried gate's Gate cell (`carried at review <n>`, written when the orchestrator raises
that gate's decision after a carry) are its only writes in the series (the `foundation`
skill's `references/state.md` § The Foundation block).

The dispatch that opens a gate's phase — each phase's first dispatch, and the one an
operator's revise or reopen answer opens — adds `foundation <phase>` to its signal,
combined with any routing signal and never replacing one (`dispatch: planner opus xhigh —
foundation architecture; effort pin`); a fix round inside the gate writes its usual line
(`— resume`, or its routing signal on a fresh re-dispatch). The reviews of each phase
count toward its own pair's cap (`resume.md` § The reduction, ROUNDS). The report shape,
the prohibitions and the fix-round rules are the Plan variant's, unchanged.

## Foundation landing variant

For a foundation run's landing step (SKILL.md § Step 1, its foundation bullet, rule 2): the
brief above, with the foundation conditional kept and the dev-flow block left out — a
landing carries its own approach and never runs /investigate or /implement. Its
`$WORKTREE` is `<U>-<step>` (a reopen's `<R>-<step>`). Files in scope are the landing's,
as the `foundation` skill's `references/state.md` § Landing lists them: its own docs plus,
except a reopen's, every deferred or carried doc set. A carried finding is not acceptance
a landing must meet: a landing renders the approved serials as they stand, and the next
phase's plan pass fixes the finding, so its Acceptance copies no `findings: carried` line.
What to do:

```
This is the <charter | architecture | docs | deferred docs | reopen <what>> landing of the
foundation series <series path, absolute>. Render the docs the Landing map names for this
landing (<absolute path of the foundation skill's references/artifacts.md> § Landing map),
and every deferred or carried set named in Files in scope, from the approved serials, read
in serial order with every Supersedes applied: <the serials, absolute>. The docs say what
the serials hold and nothing they do not.
- CLAIM.md: as <absolute path of the foundation skill's references/state.md> § Landing
  says, through the ownership:claim-md skill's write mode when your session lists it; the
  approvals' refs: <each Gates passed line it names, verbatim>.
- ADR files: one new file per ADR; an existing one is edited only in its Status line,
  marked superseded.
- In a public repo, no estate detail (host names, private paths, other repos' internals).
- No other file, and never the series itself. Commit as Commit says.
```

The orchestrator, not the implementer, writes the Landed lines (§ Foundation plan variant's
only writes).

## Review-mode fix variant

For `review <branch>` mode (SKILL.md § Usage), after the decision channel accepts
dispatching an implementer for the reviewer's findings: the brief above, with these
changes.

Replace the opening WORKTREE and verify lines:

```
WORKTREE=<the absolute worktree path `bindings.md` § Review target resolved>

First verify it exists and is on branch `<branch>` (`git -C $WORKTREE branch
--show-current`). If not, stop and report BLOCKED.
```

Base branch stays the Base binding — what Land will merge into, not what the branch was
built from. This is always dispatched with the Fix round conditional block under Commit,
even though no implementer round of this cycle produced the reviewed sha: `<n>` is the
review round already spent (the review that returned `NEEDS_CHANGES` or `SHOW_STOPPER`),
and `<reviewed sha>` is the branch's HEAD at that review, from the record sink's
`verdict:` line (`record-lines.md`). Findings are the reviewer's report,
verbatim, same as any fix round.

One addition to Prohibitions: do not touch any ref but `<branch>` itself — no
`worktree-<name>` exists here to protect, but nothing else in the repository is this
change's to move either.

## Status meanings

| Status | Means | Orchestrator's next move |
|---|---|---|
| `DONE` | Every acceptance line met, all checks green, one commit | Review (the sub-agent gate), then Land |
| `DONE_WITH_CONCERNS` | Committed and green, but the agent flagged a judgement call, or reported a foundation `REOPEN:` line | Read the concerns; raise each `REOPEN:` line first (`bindings.md` § Decisions, A foundation reopen); put the rest in the reviewer brief; Review, then Land |
| `NEEDS_CONTEXT` | Could not proceed without an answer; nothing or little committed | Answer in the record sink, re-dispatch with the answer |
| `BLOCKED` | Worktree wrong, permission denied, dependency missing | `wi block` when there is an item; raise it through the decision channel |

## dev-flow

`investigate` and `implement` ship in the dev-flow plugin beside this skill, so they are
present wherever a cycle runs; there is nothing to detect. Each owns a "Running under an
orchestrator" mode: given series, worktree and base, no git or dialogs of its own, and a
fixed return shape. The dev-flow block above only points at those modes and names the
inputs, so when either skill renumbers its steps, its own mode changes in the same commit
and this brief does not. implement's mode keeps its documentation follow-ups, so docs the
change made wrong land in the change. Bugs, chores and refactors with clear acceptance
never need the block.

## Sharpening a brief for re-dispatch

A rejected result is re-dispatched, not fixed. Add to the brief, in this order:

1. What was wrong, quoted from the check output or the diff line.
2. The rule it broke, by principle number or checklist item.
3. The specific file and shape that would have passed.

Keep the rest of the brief identical so the diff between runs is the guidance, not the
noise.
