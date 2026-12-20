# Bindings

The ten values a cycle needs from outside itself. SKILL.md § Step 0 resolves them before
any dispatch; every brief, check and landing step reads them from here, never from a
particular repo convention.

A **caller** (a skill that runs cycles, such as `librarian-mode`) supplies each value in
its handoff. A caller's handoff missing a binding is a setup error: stop and name the
missing binding; never fall back to standalone resolution under a caller. A
**standalone** run (the user invoked `/dev-cycle`) resolves each binding itself, in the
order given, and asks the user only where the table says so.

## The ten

| Binding | What it is | Standalone resolves |
|---|---|---|
| **Ground** | What may be touched at all | CLAUDE.md's `## Librarian` `Scope:` minus its `Exclude:` when that section exists (§ A librarian's repo); otherwise the whole repo. Never `.claude-sandbox/` or `.claude/` |
| **Files in scope** | What this change may touch, inside Ground | The item's or plan's files to modify, or the cycle brief's list; when none names files, `undeclared` (§ Undeclared files) |
| **Checks** | Repo commands every change must pass, on top of the generic checklist | § Checks below |
| **Workflow** | Free-text repo workflow notes the change must follow | A `Workflow:` line in CLAUDE.md's `## Librarian` section, read only; otherwise none |
| **Base** | The branch the worktree starts from and the merge lands on | Named by the item or plan (implement's recorded base, re-verified); otherwise the default branch, § Base |
| **Model floor** | The lowest tier any role on this change may run; and its second pin kind, the **effort pin**: the lowest effort for planner and implementer dispatches (SKILL.md § Step 2 rule 8) | A `model: <tier>` line and/or an `effort: xhigh` line in the item body, or the invocation's own words ("at least opus", "at xhigh"); otherwise none |
| **Record sink** | Where the run's record lines are appended (`record-lines.md`) | The item body when a store holds the target; otherwise always the scratchpad run record, `<scratchpad>/dev-cycle/<slug>/record.md`. Never a file in an investigation series: series files belong to `/implement` and are append-only. An item body is durable across sessions; **a scratchpad sink is session-scoped by contract**, so a store-less run's record cannot be read outside the session that wrote it (or one that inherits the same scratchpad) — Step 0's summary says so |
| **Decision channel** | How a decision reaches a human, and the channel's **durability**: **durable** when the question outlives the session that raised it and a human answers it to whichever session reads it next (a caller's channel on an item in the store), **ephemeral** when it exists only as a live prompt in this session. A caller states the durability with the channel; a channel supplied without it is a missing binding. A caller may also bind a **caller's stop** with it: what, besides § Decisions' guard, stops a round past the fourth review from opening unasked; none bound means none | AskUserQuestion, or § Decisions' numbered prose list for two or more or with an agent in flight — both **ephemeral**; written per the `operator-interaction:decisions` skill when the session lists it (§ Decisions) |
| **Terminal action** | What Land does with a `CLEAR`, checked branch | Asked once at Land, § Landing |
| **Series home** | Where the plan phase writes an investigation series | `$MAIN/.claude-sandbox/investigations/<slug>/`, the canonical path `/implement` reads |

`<scratchpad>` is the session scratchpad the system prompt names; `<slug>` is the item id,
the series slug, a kebab-case name made from the cycle brief's goal, or — `review
<branch>` mode with no other target — `<branch>` with every `/` written `-`.

## What a librarian binds

For reference, the values `librarian-mode` supplies (the `librarian-mode` skill's
`references/cycle-bindings.md` is authoritative, summarised one line each in its SKILL.md
§ The cycle):

| Binding | Librarian value |
|---|---|
| Ground | CLAUDE.md `## Librarian` `Scope:` minus `Exclude:` |
| Files in scope | The feature item's files, from factoring |
| Checks | `## Librarian` `Checks:` |
| Workflow | `## Librarian` `Workflow:` |
| Base | `main`, unless the item names another |
| Model floor | A `model:` pin and/or an `effort:` pin in the item body |
| Record sink | The item body |
| Decision channel | `decision N:` appended to the item, carried under `decisions needed` in its Report — **durable**; caller's stop: a hold in force (the `librarian-mode` skill's `references/cycle-bindings.md` § Hold) |
| Terminal action | `git merge --no-ff` into local `main`; the push is the librarian's, after its Report; an item naming another base merges into that base, never pushed |
| Series home | `$MAIN/.claude-sandbox/investigations/<slug>/`, as standalone — tooling state like the store, written by the cycle, never a custody edit; agents write there only the series, and dispatched commits never include `.claude-sandbox/` |

## A librarian's repo

A standalone run in a repo whose CLAUDE.md carries a `## Librarian` section honours it,
read only: Ground is its `Scope:` minus its `Exclude:` (a section with no `Scope:` line,
or `whole repo`, means the whole repo), and its `Checks:` and `Workflow:` feed those
bindings as the table says. The run never refuses because of it and never widens it: a
path outside that Ground is out of scope like any other — the implementer lists it under
OPEN QUESTIONS, and a diff that touches it is a finding at medium. The section is never
written from a cycle.

## Undeclared files

When neither the item, the plan nor the cycle brief names the files to change, the Files in
scope binding is `undeclared` — never a guess. The implementer brief then says
`Files in scope: undeclared`, and the implementer lists every file it changed under
CHANGED with a one-line reason each. The reviewer grades each changed file against the
item's or plan's intent: a file the intent does not justify is a finding at medium. A
declared list keeps the stricter rule: anything outside it is a finding at medium.

After each implementer return, the orchestrator merges that round's CHANGED into one
cumulative block in the record sink — a fix round's CHANGED lists only its own files:

```
changed:
- <path> — <one-line reason>
```

A file changed again keeps one line, with its latest reason. The review brief pastes this
block, and the checklist's scope check (section 1) compares the diff against it.

## Authoring rules

A change that adds or edits a skill points its implementer and reviewer at kit-dev's
create-skill skill (soft): the installed plugin's copy, found as `wi` is (§ Store), the
install record ranked against `$WORKTREE`. The copy in the change's worktree is never used,
this kit's own included: the rules a skill change is built and reviewed against never come
from the tree under review:

```bash
P="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins"; case $P in /*) ;; *) P=/dev/null/plugins;; esac
IP="$(python3 -I - "$P/installed_plugins.json" kit-dev@kmacmcfarlane "$WORKTREE" 2>/dev/null <<'PY'
import json, os, sys
try:  # any failure here means the record cannot answer: exit 1, and the cache is asked
    es = json.load(open(sys.argv[1]))["plugins"][sys.argv[2]]
    here = os.path.realpath(sys.argv[3])
    def rank(e):  # the install that applies here: deepest local/project path, then user
        pp = e.get("projectPath")
        if e.get("scope") in ("local", "project") and pp:
            pp = os.path.realpath(pp)
            if here == pp or here.startswith(pp.rstrip("/") + "/"):
                return (2, len(pp), e["scope"] == "local")
        return (1, 0, False) if e.get("scope") == "user" else (0, 0, False)
    best = max(es, key=rank)
    ip = best["installPath"] if rank(best)[0] else ""
    print(ip if os.path.isabs(ip) else "")
except Exception:
    sys.exit(1)
PY
)"; rc=$?
CS=; case $IP in /*) test -f "$IP/skills/create-skill/SKILL.md" && CS=$IP/skills/create-skill/SKILL.md;; esac
test -n "$CS" || { test "$rc" -ne 0 && CS=$(ls -t "$P"/cache/kmacmcfarlane/kit-dev/*/skills/create-skill/SKILL.md 2>/dev/null | head -1); }
if test -f "$CS"; then echo "$CS"; else echo "no create-skill found"; fi
```

The briefs' create-skill line carries the absolute path it prints, with that file's
`references/`. On `no create-skill found` the line reads instead: `no create-skill skill
found: the authoring rules are this brief's, the repo's CLAUDE.md and the review
checklist's section 2 only`. The run's result is unchanged (the checklist carries its own
copy of the key list), so the report says nothing of it.

## Review target

`review <branch>` mode's Step 0 resolves the branch's own worktree in place of Step 3
(no `worktree-<name>` branch is created), and records it as the workspace of the run's
`target:` line — `target: review <branch> <worktree path>` (`record-lines.md`) —
before any dispatch:

1. The main checkout is already on `<branch>` (`git -C "$MAIN" branch --show-current`
   equals it): the worktree path is `$MAIN` itself for reading and reviewing — there is
   no separate worktree to add. Land is different: merging still needs the main checkout
   on `<base>` (SKILL.md § Step 5.3), which case 1 does not satisfy, and the cycle never
   checks `<base>` out over `<branch>` to get there. Land in this case stops and asks
   instead of merging (§ Landing below, `troubleshooting.md` § Landing).
2. Otherwise, an existing worktree already checked out on `<branch>`: `git -C "$MAIN"
   worktree list --porcelain`, matched against `refs/heads/<branch>`. Use its listed path
   as is.
3. Otherwise add one, on the branch itself, at `.claude/worktrees/review-<slug>`, `<slug>`
   being `<branch>` with every `/` written `-` (§ The ten, `<slug>`):

   ```bash
   git -C "$MAIN" worktree add .claude/worktrees/review-<slug> <branch>
   ```

   The same `.git/info/exclude` check as Step 3 applies before adding it. The path that
   command takes is relative to `$MAIN`; what is recorded is the absolute one,
   `"$MAIN"/.claude/worktrees/review-<slug>`.

Every later step reads the worktree by this resolved absolute path, as the `target:`
line carries it, never reconstructed as `"$MAIN"/.claude/worktrees/<name>` — cases 1 and
2 do not live there.

Base still resolves as usual (§ Base below) — it is what Land would merge into, not what
the branch was built from. Files in scope, when a caller, item or plan names them, still
bounds the reviewer's per-file grading, same as any other run; `undeclared` when nothing
does, and the reviewer grades the whole diff against the recorded Intent (§ Intent)
instead of an implementer's per-file reasons.

## Intent

`review <branch>` mode with no work item or plan (SKILL.md § Step 0.2) has no acceptance
to grade against. Before dispatching the reviewer, collect one: ask the user for a
one-line intent in the same question as any other Step 0 ask; if none is given, record
`intent: commit messages are the intent` and use the branch's own commit subjects
(`git -C <worktree path> log --oneline <base>..<branch>`) as what the reviewer grades
against. Record it as `intent: <one line>` (`record-lines.md`) in the record sink.

In this mode, "Files changed, with reasons" in the review brief holds the branch's own
commit list, not the orchestrator's `changed:` block — there was no implementer round to
build one from. The reviewer grades each changed file against the recorded Intent instead
of a per-file reason; a file the Intent does not plausibly cover is still a finding at
medium, but § Undeclared files' "no reason" rule does not apply here — a changed file is
never itself a medium finding merely for lacking a one-line reason, since no implementer
wrote one.

## Record line shapes

Moved to `record-lines.md`, the one copy.

## Checks

Take the first source that answers:

1. A `checks:` line already in the record sink — a resumed or re-run target never asks
   twice.
2. `Checks:` in CLAUDE.md's `## Librarian` section, when the section exists. Read only.
3. Detect, then **ask once**. Look, do not run: read the files named below. Offer at most
   three detected commands in one AskUserQuestion multiSelect question, recommended
   first, then always `None beyond the generic checklist` last; list any further
   detections in the question text so the user can paste them into Other. Ticked
   commands and Other text are the checks; an empty submit or only `None…` means none;
   `None…` ticked alongside commands is ignored.

| Evidence | Offered command |
|---|---|
| `go.mod` at the root | `go test` with the all-packages pattern: `.` then `/...`, written joined (split here only to pass the dot-slash lint) |
| a `Makefile` with a `test:` target | `make test` |
| `package.json` with a `scripts.test` entry | `npm test` |
| `scripts/check-*.sh` | each script, by path |
| `plugins/*/hooks/tests/` | `(cd plugins/<p>/hooks && python3 -m unittest discover -s tests -q)` |

Record the answer in the record sink as one line, `checks: <cmd>; <cmd>` or
`checks: none`. **Never write CLAUDE.md** — not a `## Librarian` section, not a new
`## Checks` section. The answer belongs to the run's record.

## Base

A base named by the item or the plan wins; re-verify it exists
(`git -C "$MAIN" rev-parse --verify <base>`). Otherwise detect the default branch, do not
assume it:

```bash
git -C "$MAIN" symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##'
```

Empty (no remote, or no remote HEAD): the branch the main checkout is on, stated in the
Step 0 summary so the user can correct it. A non-default base is never chosen silently.

## Decisions

A caller's channel is used as bound. Standalone: exactly one pending decision goes
through AskUserQuestion, whose options carry the choices, recommended first (the
dialog's own convention) — only while no agent of this session's can be running, since a
dialog blocks an agent's return until answered. Two or more, or one raised while an agent
may be in flight, go as one numbered prose list — one decision per number, each with its
own recommendation and its options in (a), (b), (c) order with their impact, the
recommended one in bold, never moved first — so the user answers by number. The cycle's
own evidence is the record sink (an `agent:` line with no `return:` or `verdict:` after it
is in flight); ListAgents covers the session's other agents.

When the session lists the `operator-interaction:decisions` skill (a soft dependency),
load it and write every decision-channel decision to it, whatever the channel. That covers
the decisions this section and SKILL.md send "through the decision channel". It includes
its content floor, its list line / card / block, its order, the echo of a reply, and the
read-back on a one-way choice in a ⚠ decision. A caller's channel still decides where the
decision goes and what the store records. Standalone, those decisions go as text per the
skill, not through AskUserQuestion: a dialog cannot carry the floor, the hint or the echo.
Step 0.2's brief confirmation, the checks question and Land's terminal-action question are
not decision-channel decisions; they stay dialogs, as the skill allows — the first two
come before any dispatch, the third after a `CLEAR` with no agent of the cycle's left
running. Any of the three raised with an agent still in flight (an `agent:` line with no
`return:` or `verdict:` after it, or one ListAgents lists as running) goes as the numbered
list above instead — a resumed run is the likely case.

With the skill or without it: never ask in the same turn as a heavy analysis; end the
turn with the analysis and ask in the next. Append each raised
decision to the record sink as `decision: <question> — options: <a> | <b> | <c>` before
asking — the question in full and its options in letter order, the recommended one
marked `[recommended]`, so the line can be put to a human verbatim by a reader who was not
there — and the reply as `answer: <decision> — <reply>` (`record-lines.md`) as soon as it
arrives.

**What a cap ends in** (SKILL.md § Step 4.3; answers 114 (b), 137, 139 (a), 140 (a), 145
(a), 416). Read at every verdict that is not `CLEAR`, after the round tally (§ The round
tally) and before a round opens or anything is raised. Every counted review here is a
counted review **of this phase** (ROUNDS, `resume.md`, which counts from the phase's
`target:` line).

**The cap is reached** at the phase's fourth counted review and at every counted review
after it (ROUNDS, `resume.md`, which counts from the phase's `target:` line); rounds 1-3
open unasked.

**A high is left** when a finding still open is critical or high, its `Failure:` sentence
names breakage outside the change (another item, the base, a shared contract, the
operator's data or quota), or it is a must-fix with no severity whose fix the reviewer did
not give verbatim.

**The leftovers** are the findings the verdict's `MUST-FIX:` counts: each new one at medium
or above, and each earlier one at medium or above it marks PARTIAL or OPEN, counted once
when a new one restates it. They are **exact-fix** (answer 139 (a)) when the verdict is
`NEEDS_CHANGES`, no high is left, there are at most three, and each is medium and carries
the reviewer's `Fix:` — written when `review-brief.md` § Report back's conditions hold. A
`Fix:` that names more than one place, offers a menu, or targets anything but prose or
skill text counts as none. A finding from before `Fix:` existed has none; a self-review
writes none. Below the cap a `Fix:` is a suggestion: nothing grades, counts or routes on
it.

Then the first that applies:

1. **An escalation** — a `SHOW_STOPPER`, a scope change, a reversed recorded decision — is
   raised (SKILL.md § Step 4.4), at any round, the end of a granted plan path included.
2. **A plan with no high left**, at a cap or at any counted review from its fourth on,
   stops and carries: the open findings, verbatim with their severities, are **carried**
   — written onto the plan item as a `findings: carried — …` block, a rider no verdict
   carries (store-less: the record sink and Step 6's `open questions:`). Every build
   dispatched from that series copies them into its brief's Acceptance line. A series
   naming another repo's work raises its carried findings to the operator as a `blocker`
   instead; under `librarian-mode` they are forwarded to that repo's owner (its SKILL.md
   § Intake step 4), a `blocker` only when that forward lands back. Then Step 1's tail
   runs, with no fable offer (the at-the-cap stage needs a high left, and the plan stage
   is not offered at the cap: `model-routing.md` § Fable cross-checks). A plan with a high
   left at its fourth counted review is raised (step 4). A plan never takes a finish round
   (step 3).
   **Standalone, every plan cap is raised instead — a stop and a granted plan path's end included — as before answer 145 (decision 156).**
3. **Exact-fix leftovers at a cap** get one **finish round** unasked, when the previous
   counted verdict did not reach the cap, or the round after it was opened by the
   operator — an `answer:` to its decision recorded after that verdict
   (an older record's `budget:` line whose source names an answer counts the same) — so
   never two in a row unasked.
   The producer is resumed, or re-dispatched where `model-routing.md` § Rounds changes its
   tier (never you: decided on item 5bdd, authority answer 137), with
   `agent-brief.md`'s fix-round clause and its finish-round line; then the same reviewer
   is resumed with the re-review variant, which grades each finding on its failure and
   may still return findings that are not exact-fix: they meet this list at its verdict
   (answer 140 (a)).
4. **Otherwise, at a cap**: raised (an ask for another round, below). A plan with a high
   left is raised the same way; the at-the-cap fable offer is an option of its decision
   (`model-routing.md` § Fable cross-checks).
5. **No cap**: the next fix round opens unasked, whatever is left, a high included.

**Past the fourth review** (answer 145 (a), its guard on the finish round), the finish
round (step 3), the only round that opens unasked after the fourth counted review, opens
only when both hold, and is otherwise raised as an ask for another round:

- the **caller's stop** does not stop it (§ The ten, Decision channel); standalone binds
  none;
- a **fresh weekly reading**, taken at that moment with the `librarian-mode` skill's quota
  sense and `--read-only`, run by the guarded command of its
  `references/budget.md` § Running it, exists and is not below the reserve
  (`model-routing.md` § Below the quota reserve). Here **no signal is a stop**, not a
  pass: a round spent unasked needs evidence the quota is there.

No standing grant is needed: the cap is the grant. Before answer 145 a standalone run
raised every cap, and a librarian took at most one extra build round under a standing
grant; a finish round past the fourth review running unasked, standalone too, is the
loosening the answer named. A round an operator's answer opens is the operator's and
passes no guard. Rounds 1-3 pass no guard.

**A `model: fable` pin**: its rounds run under the same cap and rules. A finish round on
it is not raised as a cap; its producer and reviewer run at fable; the pin's own asks
still apply before each dispatch (`model-routing.md` §§ Below the quota reserve, Fable
unavailable), unless an earlier answer still covers the item. When the pin's
below-the-reserve ask and the guard fall on one round, one decision carries both, and its
answer is the pin's too.

**A round the operator granted** on a plan at a cap ends on the path the grant named: the
cap does not re-apply after it, and whatever is still open at its end, a high included, is
carried as in step 2 (8dee E2). A build's granted round meets this list again at its
verdict.

**Decided, not asked**: a stop and carry and a finish round are recorded as the caller's
decided-alone record (`librarian-mode`: a `decided:` line of class `cap` — a stop's
authority `answer 114`, a finish round's `answer 145`), written before the dispatch or the
carry, with **if left** and **what the round costs** as below. A finish round's reopen
is "say stop: the round ends and its commits do not land". Its `dispatch:` signal reads
`— finish round (exact-fix leftovers at the cap)`, or `— resume (finish round, exact-fix
leftovers at the cap)`: informational, never read by resume. Standalone has no
decided-alone record for a cap: a finish round is recorded by its `dispatch:` signal and
shows on `verified:`, and a stop and carry, where one is taken, by its `findings:
carried` block. Resume needs neither signal: an interrupted finish round re-enters at its
dispatch or return (`resume.md` Groups B, C), and a `decided:` line or a `findings:
carried` block after the last verdict means Step 4.3 ran. Under a caller, a finish round
the guard lets open carries the `decided:` line above; standalone, its `dispatch:` signal.

**An ask for another round** — a cap that is raised (above), a round the guard stops, or
any ask to open one more round — carries its justification, with the skill or without it,
so the user can weigh it: **if left**, each finding still open, its severity, what it would
break (the `Failure:` sentence of the last review's `findings:` block), and whether it
carries a `Fix:`; any finish round spent since the last answer and any `Fix <n> not
applied`. **What the round costs**, in four parts: the weekly reading (used %, the
reserve, and whether it is below), taken fresh with the quota sense `--read-only` (the
`librarian-mode` skill's `references/budget.md` § Running it); the time a round takes here
(the gap between this phase's last two `must-fix:` lines, or else the run's own rounds);
the must-fix trend (`4 → 2 → 2`), from this phase's `must-fix:` lines
(and an older phase's `cost:` must-fix count), one entry per review `<n>` — an older
spend-check line counts for the counted verdict before it, its last one per verdict — the
`must-fix:` line preferred where both name a review, so a resumed older phase is never
counted twice; and one more answer from the user if the round does not clear. With no reading, say so.
The `decision:` line carries the justification after its question, so it can still be put
verbatim — except under a caller that stores a card (librarian-mode), where the card's own
lines carry them and the headline keeps the question alone. With the skill loaded, its
floor for a round ask governs how this is written.

**A foundation reopen.** A build under a foundation (its item's parent is the item a
series' Foundation block names in its `Item:` field, the field's first word — that series
fills the brief's foundation series path — or its own series' `INDEX.md` has a
`## Foundation` block) carries the foundation line in its briefs (`agent-brief.md`,
`review-brief.md`), and a finding that would change a phase-1 or phase-2 foundation
artifact comes back as a `REOPEN:` line under the implementer's OPEN QUESTIONS or the
reviewer's NOTES, never as a fix. The orchestrator — a librarian through its own channel —
raises each one as it reads the return or the verdict, before the next dispatch or Land,
as a decision through the decision channel, per the `foundation` skill's
`references/moves.md`: the question names the artifact, the reopen the line names (Reopen
requirements or Reopen architecture) and why, and the reopen's gate (gate G1 re-runs on
the delta and the operator approves the change; or gate G2 re-runs on the delta and the
operator approves any one-way ADR change and any change to an interface's terms). Options:

- (a) **reopen, and this item stops** — the reopen is filed as its own item under the
  foundation item, the umbrella U the block's `Item:` names, and claimed at once by its
  filer (`$WI add "<reopen>" --parent <U> --tag foundation-phase --desc "foundation
  <slug>: reopen <what>" --ref <series path>`, then its key, `$WI note <reopen id> --
  "reopened by decision N on <this item>"`, then `$WI claim <reopen id>`, as the
  `foundation` skill's `references/state.md` § The work item, A reopen, files it; no
  store: Step 6's `open questions:`), and run as a foundation reopen, dispatched as its own target with
  its own record (SKILL.md § Step 1, the foundation bullet, rules 1 and 2);
  this item is handed back `$WI handoff <id> --blocked "awaiting the reopen <reopen id>"`,
  nothing landed. Once the reopen closes (its gates passed and the docs it touched landed,
  the `foundation` skill's `references/state.md` § Reopens), the stopped item is re-dispatched from
  its record with the changed artifact named in its acceptance, through a full review;
- (b) **reopen, and this item carries it** — the reopen is filed as in (a); this build goes
  on to review and Land, the finding written onto its item as a `reopen: carried` line
  (`record-lines.md`);
- (c) **answer locally** — the operator rules that no foundation artifact changes; an
  implementer's line is re-dispatched with the answer as a `NEEDS_CONTEXT` answer is, a
  reviewer's goes into the fix round as a finding (after a `CLEAR`, a fix round opened
  for it), or it is dropped on their word.

Recommend (a) when the build depends on the artifact as it stands, else (b). Why ask: it
changes what the operator approved at the gate (`your-call`); (z) decide later stops the
item as (a) does, unfiled. While it is pending, the rules below apply: on a durable
channel the item stops until it is answered.

A **pending** decision — a `decision:` with no `answer:` — never makes a run wait on a
question this session is not asking: one whose prompt is gone, or one on a durable
channel. A live prompt this session is asking is the ordinary case above, and the run
takes its answer when it comes. For the other two, the channel's durability (§ The ten)
says what the run does instead:

- **Ephemeral (standalone, or a caller binding an ephemeral channel).** A pending
  `decision:` whose prompt is gone — raised by a session that has ended, or in a prompt
  that closed unanswered — is asked again in this session, verbatim from the recorded
  line, its question and options as written. Write **no second `decision:` line**; the
  `answer:`, when it arrives, answers the recorded one. The heavy-analysis rule above
  still holds: a turn that finds it while doing heavy analysis (a resumed run's Step 0
  is one) ends, and the next turn opens with the ask — the session asks on its own, with
  no reply awaited first.
- **Durable (a caller's durable channel).** Hand back: `$WI handoff <id> --blocked
  "awaiting decision N"` (no item: a `blocked:` line in the record sink), report, and
  stop. Waiting is the caller's — its own loop resumes the target once the answer lands
  — and never the cycle's: a cycle that waited on a channel nobody was reading would
  hang.

An `answer:` is in force only while no phase line (`resume.md` § Phase lines and riders)
has been recorded after it, with one exception, the
answer to `review <branch>` mode's ask whether to dispatch an implementer for the
findings, which stays in force wherever it sits in the record until a `spent:` line
recorded after it names it. An answer out of force answers nothing: its question, when
it comes up again, is raised as a new decision.

## Never in a brief

Never tell a producer or reviewer how much quota or time is left, or that quota is
short, and never ask them to hurry or be brief to save it, in a brief, a resume
message or a fix-round message. Pacing is the orchestrator's to read, never the
agents'.

After a planner was told how little was left and a reviewer that the money was nearly
spent, the operator, quoting the librarian's own earlier promise back to it: "yea, let's
update the skill guidance to prevent 'so nobody trims their work to fit. I won't do it
again.'" A producer or reviewer that trims its work to a number it was shown spends a
later round finding what it left out. The restatements: `agent-brief.md`,
`review-brief.md`, `fix-loop.md` § A NEEDS_CHANGES round, and SKILL.md § Red flags.

## The round tally

At every counted verdict (SKILL.md § Step 4.5), append one `must-fix:` line
(`record-lines.md`): `<m>` is the verdict's `MUST-FIX:` count (`review-brief.md`
§ Report back; a self-review's own count), `?` when the report has none. Before a round
opens, a phase whose last counted verdict has no `must-fix:` line after it (a dead run)
gets one: its `<m>` is the must-fix count on the older record's `cost:` line recorded
after that verdict, when there is one, and `?` otherwise. It runs only between rounds and
reads nothing outside the record.

## Resume

Taking an interrupted run up again — the reduction, the state table and the GATE:
`resume.md`.

## Landing

Standalone, ask once at Land — AskUserQuestion, options in this order:

1. `Merge to <base> locally, no push` — `git merge --no-ff` into the local base, then the
   cycle's own worktree removed and its own branch deleted (`full` mode:
   `worktree-<name>`; `review <branch>` mode: only a worktree this cycle added itself at
   `.claude/worktrees/review-<slug>` — never `<branch>`, which is the author's and is
   never deleted). Nothing leaves the machine.
2. `Leave the branch` — no merge; whatever the cycle itself added (the worktree, and in
   `full` mode `worktree-<name>`) stays for the user; the item, when there is one, gets a
   handoff instead of `wi done`. `review <branch>` mode never touches `<branch>` itself
   either way — it was never the cycle's to remove.
3. `Merge and push` — option 1, then `git -C "$MAIN" push origin <base>`, fast-forward
   only, never `--force`.

`review <branch>` mode merges `<branch>` itself in place of `worktree-<name>`:

```bash
git -C "$MAIN" merge --no-ff -m "<message>" <branch>
```

from the worktree path § Review target resolved, once the main checkout is on `<base>`
(SKILL.md § Step 5.3) — the same requirement `full` mode has. § Review target's case 1
(the main checkout already on `<branch>` itself) never satisfies that on its own:
checking `<base>` out over `<branch>` to get there would mean checking out over the
user's own work, which the cycle never does. **Case 1 at Land stops and asks**
(`troubleshooting.md` § Landing, "the main checkout is not on the base") instead of
merging — the user switches the main checkout to `<base>` themselves and Land re-runs
its checks and diff, or picks `Leave the branch`, which never needs the main checkout
touched. Cases 2 and 3 (an existing or added worktree elsewhere) merge normally once the
main checkout, separately, is on `<base>`; cleanup then removes only a worktree case 3
added, never `<branch>` itself.

Never push unless the user picked option 3 or the invocation asked for it in words. A
rejected push is never pulled, rebased, reset or forced past: fetch, show the incoming
commits and ask once whether to merge `origin/<base>` in — a checked merge, every Check
re-run before the push, a conflict or red check aborting it — or leave the local merge
unpushed (`troubleshooting.md` § Landing, "Push rejected", which follows the
`librarian-mode` skill's `references/troubleshooting.md` § Push rejected).

Option 3 (or a push the invocation asked for in words), once the push succeeds, also means
Step 6 adds one team summary after the Report — a push left rejected gets none. The shape
is the `librarian-mode` skill's `references/team-summary.md`, read there and not restated
here, with one clause read against this cycle instead of a librarian's: its commit-range
recipe reads `main`/`origin/main` as `<base>`/`origin/<base>`; its librarian-only timing
(the `incoming:` lines, the `librarian-mode` skill's `references/report.md`,
`ending-the-session.md`, 75%/DUE, noting `origin/<base>` before each push) does not apply
— the summary simply follows the four lines; and its bullets cover only this cycle's own
landing — another commit the push carried is noted as not the cycle's, or folded into the
housekeeping area.

## Store

A work-item store is optional. Look in the main checkout for `.work-items/`, then
`.claude-sandbox/work/`, then `.work/` (the last two are old locations `wi` still finds); the
first that holds `items/` is the store. No store: the record sink is the scratchpad run
record, and nothing is filed. Never run `wi init` from a cycle.

The snippet exports the store under both `WORK_ITEMS_ROOT` and the deprecated `WI_ROOT`, so an
installed `wi` older than this copy still finds it; every later assignment of either name sets
both. A step that commits the store runs `$WI commit -m "<message>"`: under `wi`'s lock it
commits the store's own files into the repo that holds them (the store's own repo, or the host
or sidecar repo that tracks it), and prints `nothing to commit` for a store that repo ignores.
Never commit the store with `git` directly. Run the repo's own pre-commit checks on `git -C
"$WORK_ITEMS_ROOT" diff HEAD -- .` and the store's untracked files before `$WI commit`. A `wi`
without `commit` (`invalid choice: 'commit'`, exit 2) is older than this text: take the store's
lock and commit by hand, `flock -w 10 "$WORK_ITEMS_ROOT/.lock" git -C "$WORK_ITEMS_ROOT" commit
-q -m "<message>" -- .` after the same `flock … add -A -- .`, and skip it when that repo
ignores the store (`git -C "$WORK_ITEMS_ROOT" check-ignore -q "$WORK_ITEMS_ROOT"` exits 0);
there, any other exit than 0 or 1 means the snippet was not run in this call: re-run it
first. The store still outlives the session on this checkout, and any history it keeps lives
in the store's own repository, never the host's.

`wi` itself comes from the installed `work-items` plugin: the install record, then the cache
only when the record cannot answer. No path under the working checkout is ever used, this
kit's own included, since any repo can carry a `wi.py` of its own or name itself
`kmacmcfarlane`; to run an in-tree `wi.py`, run it by its path, an explicit act. This
is dev-flow's canonical copy of the lookup: every dev-flow
skill that drives `wi` (`investigate`, `implement`, `librarian-mode`, `foundation`) runs this
snippet and names it rather than restating it. The research plugin keeps its own copy
(the research plugin's `research` skill's `references/intensity-and-routing.md` § Resolving
the store), by the operator's 2026-10-02 ruling that the research skills stay separate from dev-cycle; a change
to `wi`'s install path touches every copy named here, and the work-items launcher beside `wi.py`, which
carries the same install-record pick. Two more copies, context-guard's checkpoint skill
(§ Reaching `wi`) and ralph's backlog YAML skill (Reaching `wi`), are held byte-equal to
this one by the kit-dev plugin's `tests/test_checkout_lookups.py`, and its
`tests/test_lookup_guard.py` holds every lookup copy to one template:

```bash
MAIN=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) && MAIN=${MAIN%/.git} || MAIN=$PWD
for d in "$MAIN/.work-items" "$MAIN/.claude-sandbox/work" "$MAIN/.work"; do test -d "$d/items" && { export WORK_ITEMS_ROOT="$d" WI_ROOT="$d"; break; }; done
P="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins"; case $P in /*) ;; *) P=/dev/null/plugins;; esac
IP="$(python3 -I - "$P/installed_plugins.json" work-items@kmacmcfarlane "$MAIN" 2>/dev/null <<'PY'
import json, os, sys
try:  # any failure here means the record cannot answer: exit 1, and the cache is asked
    es = json.load(open(sys.argv[1]))["plugins"][sys.argv[2]]
    here = os.path.realpath(sys.argv[3])
    def rank(e):  # the install that applies here: deepest local/project path, then user
        pp = e.get("projectPath")
        if e.get("scope") in ("local", "project") and pp:
            pp = os.path.realpath(pp)
            if here == pp or here.startswith(pp.rstrip("/") + "/"):
                return (2, len(pp), e["scope"] == "local")
        return (1, 0, False) if e.get("scope") == "user" else (0, 0, False)
    best = max(es, key=rank)
    ip = best["installPath"] if rank(best)[0] else ""
    print(ip if os.path.isabs(ip) else "")
except Exception:
    sys.exit(1)
PY
)"; rc=$?
WI_PY=; case $IP in /*) test -f "$IP/skills/work-items/scripts/wi.py" && WI_PY=$IP/skills/work-items/scripts/wi.py;; esac
test -n "$WI_PY" || { test "$rc" -ne 0 && WI_PY=$(ls -t "$P"/cache/kmacmcfarlane/work-items/*/skills/work-items/scripts/wi.py 2>/dev/null | head -1); }
if test -f "$WI_PY"; then WI="python3 $WI_PY"; echo "$WI"; else WI=no-wi-found; echo "no wi found"; fi
```

The last line binds `WI` only to a file that exists: with none, `WI_PY` is empty, and
`python3` with no script name would take the verb as a script to run from the working
directory, or read one from stdin. So `no wi found` binds `WI` to a name that is no command,
and a `$WI` call run by mistake fails with exit 127 instead of running anything. The
install-record read runs `python3 -I`, so a `json.py` in the working directory is never
imported. The install record holds one entry per install scope, so the read takes the entry
that applies to this repo, never the first listed: a `local` or `project` entry whose
`projectPath` is the main checkout or a directory above it (the deepest, `local` before
`project`), else the `user` entry; `$MAIN` serves only that ranking.

Each step guards against a path the checkout could supply:
- `P` is kept only when absolute; a relative `CLAUDE_CONFIG_DIR` or `HOME` would resolve
  against the working directory, so it becomes a path that cannot exist.
- The read exits non-zero, kept as `rc`, when the record cannot answer: missing,
  unreadable, malformed, or holding no entry for the key. Otherwise it prints the applying
  `installPath` when absolute, or an empty line when no entry applies here.
- A hit is used only when it is absolute (the `case` line), so a relative `installPath`
  never resolves against the checkout.
- The cache is asked only when `rc` is non-zero. A record that holds the key but no entry
  for this repo is a miss, never the cache: a real `installPath` is itself a cache copy, so
  an unconditional cache step would hand back another project's install. Another project's
  install never answers.

No checkout file adds an install-record entry or a cache copy; an install the operator
accepted, including one a repo's project settings propose, is trusted at both steps. The
authoring-rules lookup above runs this same pick with its own plugin's key, against
`$WORKTREE`. dev-flow's `tests/test_lookup_runs.py` runs both.
`${CLAUDE_PLUGIN_ROOT}` is dev-flow's root and carries no `wi`. Shell state does not outlive
one Bash call, so a later call uses the command the snippet printed, with its absolute path,
or runs the snippet again.

A store with `no wi found`: run no `wi` command; say once that `work-items` is not
installed, or installed only for another project, or its recorded install is incomplete
(update or reinstall it), and run with the scratchpad record as the sink.

The same resolved line, with absolute paths, is what the briefs' `CLI:` line carries.
