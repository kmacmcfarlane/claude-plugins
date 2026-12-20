# Gates

Loaded from `foundation` at the end of every phase. A gate blocks the next phase until its
three parts hold, in order: the exit checklist, a fresh review returning `CLEAR`, and the
operator's approval where the gate is theirs. A gate after a reopen runs on the delta only
(`references/moves.md`).

## 1. The exit checklists

Run by the session itself, before any reviewer is dispatched. A failed line is fixed in the
draft, or recorded as a hold the checklist allows, before the review.

**Gate G0 — discovery**

- Every spike the Frame named has a result, or the operator's recorded waiver, or for a
  spike only building can answer the line below.
- A spike only building can answer has, in place of a result, its filed Probe-ahead item
  (standalone) or the Open Question naming it (under an orchestrator), recorded as a hold
  at gate G0: a Held row naming what needs its answer.
- The prior-art spike names where it searched, and each candidate's fit against the stated
  wants, its licence and its maintenance, with sources.
- Every finding is sourced: a research report, or marked `unverified (research not run)`
  when research did not run.
- Each spike records the intensity it ran at, and whether that was the operator's answer
  or the default.
- A build, extend or adopt recommendation with its reason, naming the candidate for extend
  or adopt.
- Every question a spike raised is triaged: verified, asked, or held for requirements.
- Nothing here decides a requirement or a mechanism.

**Gate G1 — requirements**

- The block holds the `G0 passed` line, or its discovery row reads `skipped (<why>)`:
  requirements never pass before gate G0.
- The charter holds no architecture: no stack, storage, protocol, component or mechanism
  choice; one the operator stated is a constraint with its source, its design left to
  phase 2.
- Every goal has a requirement or a quality scenario.
- Every requirement has an id and a goal, and is testable.
- 3–5 quality scenarios, each with a measure.
- At least one non-goal.
- Every constraint names its source.
- Every term used in two senses is in the glossary.
- Scope is written as a claim (or proposed), through the `ownership:claim-md` skill when
  the session lists it, and is consistent with the neighbours' claims where they have them.
  Without the skill, the claim is proposed in the series, unchecked, and that is disclosed
  (SKILL.md § Composition).
- Every inferred line is confirmed by the operator, or held.
- Every provisional item's operator words are quoted with their source (`item <id>`), or
  held (`references/state.md` § Provisional features).
- Every held question names what it is needed by.
- The prompt list was run (`references/prompt-list.md`).

**Gate G2 — architecture**

- Every quality scenario and requirement appears in the traceability table, or was moved
  to a non-goal or to Later with the operator's answer.
- Every one-way decision is an ADR with its alternatives.
- Every ADR has its file name (`docs/adr/NNNN-<title>.md`, the next free number) and its
  Status ready for the landing.
- The contracts match the claim's `## Boundaries` and `## Interfaces`: each contract is an
  item or an interface there, defined on the side the claim names. A contract the claim
  lacks, or puts on the other side, is a claim change: a requirements reopen
  (`references/moves.md`), and the operator's (§ 3). An interface's terms
  (`references/moves.md` § The rows), for each interface the claim names, are drafted here
  as its claim lines, and the operator approves them with this gate (§ 3).
- The threat and privacy model ran, or its one-line skip is recorded.
- Every H risk has a mitigation or a spike.
- The pre-mortem prompt ran (`references/prompt-list.md` § Pre-mortem).
- Every factored-out aspect's seam is a constraint the architecture keeps.

**Gate G3 — the phased plan**

- Features are independently landable, a walking skeleton first.
- Every requirement is served by a feature, or listed Later or as a non-goal.
- Every feature has acceptance traced to ids, a test plan and deps.
- Every held question is mapped to the feature that needs it.
- The claim is read again before the plan is final: no feature acts outside its areas, or on
  a boundary item a neighbour defines without a step that coordinates there first.
- The plan serial carries `Implementation Approach`, holding the Features table.
- Every Features row has its filing columns, each within what `references/artifacts.md`
  § Templates, The filing columns, allows: an Action, a Title, a Name, a Type, a Priority.
- Deps are acyclic, each naming an earlier row's `F<n>` or an existing item.
- No row duplicates an open item in the store, checked against the store's open items the
  review brief pastes at this gate (with no store, the check is skipped and says so); at a
  G3 re-run, a revised row's own item (found as `references/state.md` § The work item,
  How a row's item is found, says) is not a duplicate. A `reshape <id>` row's own item,
  `<id>`, is never its duplicate, nor is a provisional item the reconciliation replaces
  with that row.
- Every provisional item in the block's Provisional list has exactly one outcome in the
  plan's Provisional reconciliation table (`references/state.md` § Provisional features):
  a reshape names the one row whose Action is `reshape <its id>`, a replace the `add` rows
  it becomes, a drop its reason. Every `reshape <id>` row names an open item that is
  provisional, or at a G3 re-run a revised row's own item.

**The lite size** runs one gate: G3's checklist, plus G1's lines for requirements, quality
scenarios and inferred lines, and G0's lines when discovery ran.

## 2. The fresh review

One `dev-flow:reviewer` agent, `model: opus`, that never saw the drafting: never a fork,
never this session. Brief it with the plan-review variant of the `dev-cycle` skill's
`references/review-brief.md`, which already names the gate checklists for a foundation
series, plus:

- the phase's checklist above, pasted in full;
- the bar: flag only what affects correctness or the stated requirements; style, wording
  and preference are not findings;
- for a gate after a reopen, the reopen serial and its impact list, and "review the
  change and what the impact list names, not the whole phase".

The verdicts, the severity scale and the fix loop are dev-cycle's: medium and above must
be fixed. The `dev-cycle` skill's `references/fix-loop.md` says who is resumed and who is
re-dispatched, and its SKILL.md § Step 4.3 sets the cap. A revision is a new serial with a
`Supersedes` block, never an edit. Under `dev-cycle` or `librarian-mode` this whole part is
theirs: the skill writes the phase and returns, and the orchestrator reviews it.

## 3. The operator's approval

Who approves which gate (operator decision 195, answered (a) on 2026-10-09; gate G0 added
with all three parts on the operator's answer of 2026-12-18):

| Gate | The operator approves | Reported only |
|---|---|---|
| G0 discovery | always: build, extend or adopt | — |
| G1 requirements | always | — |
| G2 architecture | each one-way ADR, the terms of an interface the claim names, drafted or changed at this gate, and any other change to the repo's `CLAIM.md` (a substance change, as the `ownership:claim-md` skill's substance rule defines it) | everything else in the phase |
| G3 the plan | always, since it files work | — |

A G2 with no one-way ADR, no interface terms drafted or changed and no claim change passes
on the reviewer's `CLEAR` and is reported to the operator in the Report, not asked. A G2
whose review carried instead (the `dev-cycle` skill's foundation bullet) is asked, with the
carried findings. The G3
decision then carries a short architecture summary (the strategy bullets, the ADRs and the
H risks, a few lines), so the operator has read the architecture before approving the plan
built on it.

**The G3 decision shows the item set**, always: one line per Features row, its `F<n>`,
Title, Name, Type, Priority and Deps, so the operator approves the exact items the filing
files (`references/state.md` § The work item, After gate G3 is approved).

After an approval at gate G1 or G2 (or a reported G2's `CLEAR`), the phase lands before its
item closes (`references/state.md` § Landing); a lite run lands after its one gate, before
the filing.

**The decision**, one per gate, put to the operator per the `operator-interaction:decisions`
skill when the session lists it, else as a plain lettered list in prose:

- (a) approve; at gate G0, approve: build | extend <what> | adopt <what>;
- (b) approve with holds — name the held rows; the gate passes when nothing it approves
  depends on one (the reviewer checked this);
- (c) revise — the operator's words go into a new serial and the gate re-runs on it;
- (d) reopen an earlier phase — a move (`references/moves.md`), **offered at a full run's
  gates G2 and G3 only**: at G0 there is no earlier phase; at G1 the only earlier one,
  discovery, is evidence with no move tier, so a change to the G0 answer there is (c)
  revise; a lite run has one gate, so a change there is (c) revise. At G2 a change that
  touches only architecture is (c) revise, never a reopen. A reopen re-runs only the
  earlier gates it touches. **The held gate** is the gate a (d) answer was given at: it
  stays U's, re-run by U's own fresh pass when the reopen closes, and the reopen's
  impact list never names it or any later gate, nor marks them `re-run after`; a reopen
  raised after G3 (from a build) holds none;
- (z) decide later — the run stops at this gate; with a store, the question is a
  `decision N:` line on the gate's phase item (lite: the foundation item), so `wi
  needs-input` lists it there (`references/state.md` § The work item).

The approval is recorded where the next writer reads it: in the next serial's Confirmed
Assumptions ("Gate G1 approved by the operator <YYYY-MM-DD>"), and in `INDEX.md`'s
Foundation block, as the gate's row and its line under Gates passed,
`G<n> passed <date> (<repo>#<N> | reported | in session)`, ending ` after <reopen serial>`
for a gate a reopen re-ran (`references/state.md` § The Foundation block). G0's line ends
with its answer, `— <build | extend <what> | adopt <what>>`, and an adopt ends the run
(`references/state.md` § The work item, After an adopt). A reported G2
gets its line too, with the ref `reported`. The line is the series' own record, so a series
moved to another repo still knows which gates passed; the item's `answer N:` line stays
behind in the old repo's store, a second source when a session can see it. G3 has no next
serial: its approval is the item's `answer N:` line and the block's `G3 passed` line. A
standalone run writes each gate's line when it records the approval. Under an orchestrator
the orchestrator writes each gate's line itself, right after the approval (or a reported
gate's `CLEAR`) and before any next dispatch, or with none to follow, as for a reopen's
last re-run gate — its only writes in the series, with the Landed lines and a carried
gate's Gate cell (`references/state.md` § The Foundation block); the planner fills the
gate's row. G3's
line comes before any filing (`references/state.md` § The work item).

**Unattended runs.** The build decision and the requirements belong to the operator, so an
unattended run runs discovery with every question held and stops at gate G0. It never
approves a gate itself.
