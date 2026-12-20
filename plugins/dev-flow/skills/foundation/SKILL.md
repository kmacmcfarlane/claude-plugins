---
name: foundation
description: Lay a project's foundation before its first feature — frame what the operator already wants, then discovery spikes (prior art first: build, extend or adopt), then requirements (intent, goals and non-goals, requirements, quality scenarios, constraints, glossary, scope and claim), architecture (context, strategy, traceability, contracts, ADRs, risks and spikes) and a phased plan, each phase ending in a review gate, with named moves to reopen a phase, hold a question, factor an aspect out or probe ahead. Use when the user says "foundation", "green-field", "new project", "requirements and architecture", "what should we build first", or when a new repo or a large new aim has no requirements yet; also to retrofit an existing plan series. Not for a scoped bug or feature (investigate) or a broad landscape question (deep-investigation).
argument-hint: "[wi-id | slug | description] [discovery | requirements | architecture | plan | all] [--lite | --full] [--retrofit]"
---

# Foundation

A foundation session settles what a new project, or a large new aim inside an existing repo,
must do and how it will be built, before its first feature: discovery (has someone built
this already?), then requirements, then architecture, then a phased plan. Each phase writes
one serial of an investigation series and ends in a **gate** that blocks the next phase.
The **moves** let a later phase reopen an earlier one, hold a question, factor an aspect
out or probe ahead, so the run is not a waterfall: questions are raised in any phase, and
where an answer lands is a rule, not a judgement.

The series format is the `investigate` skill's `references/investigation-format.md`,
including its § Foundation series. **Read it before writing anything.** The artifacts and
their templates are in `references/artifacts.md`.

## Usage

`/dev-flow:foundation [<wi-id> | <slug> | <description>] [<phase>] [--lite | --full] [--retrofit]`

- No phase runs the whole session, Steps 0–6, stopping at each gate the operator owns.
- A phase (`discovery`, `requirements`, `architecture`, `plan`, or `all` for a lite run)
  runs that one phase and its gate: the form an orchestrator dispatches (§ Running under an
  orchestrator).
- An existing foundation slug resumes it: read the whole series and its `INDEX.md`
  Foundation block, and take up the place `references/state.md` § Finding the place
  names, its first matching row. Gate status is read from the
  series first, the block's Gates passed lines, so a series moved to another repo resumes
  where it stopped; the foundation item (the umbrella U) and its phase items, when visible,
  are a second source (`references/state.md` § The Foundation block). Dispatching U, any
  of its phase items or the slug to the `dev-cycle` skill runs one record, U's, at the
  same place. A moved series with G3 passed and no
  foundation item here files its features here under a new one, carrying the original
  approval, or lists them with no store; it never re-runs a gate or re-files in the old
  repo (`references/state.md` § The work item, A moved series past G3).

**The floor.** When the result could be described in one sentence, this is not a foundation
session: use `investigate`, or no plan at all.

## The moves

Any step may take a move. The full rows and the reopen procedure are in
`references/moves.md`.

| Move | When | Effect on gates |
|---|---|---|
| **Raise** | any time a question appears; triaged first (verify, ask, or record as external); a reopen found in a feature's build is raised by the build (`references/moves.md`) | none by itself |
| **Answer locally** | the answer touches no phase-1 or phase-2 artifact | none |
| **Reopen architecture** | the answer changes a phase-2 artifact and no phase-1 one | gate G2 re-runs on the delta; G3 only for the features the impact list names |
| **Reopen requirements** | the answer changes any phase-1 artifact | gate G1 re-runs on the delta, with the operator; later gates only for what the impact list names |
| **Hold** | a question the current phase does not need | a gate passes with holds when nothing it approves depends on one |
| **Factor out** | an aspect with its own aim, another repo's claim, or a later horizon | none; its seam is checked at gate G2 |
| **Probe ahead** | only building can answer it, or data must start accruing now | none; a spike item, never a substitute for a gate |
| **Re-size** | the problem is bigger or smaller than the size chosen | the new size's gates apply from here |

A reopen is a serial of its own, `NN_reopen-<what>.md`, with an impact list read off the
traceability table. A later phase never edits an earlier serial and never absorbs a
requirement change as a plan fix.

---

## Step 0 — Frame

1. **The target.** The repo (the working directory's git root, confirmed). When the owning
   repo does not exist yet, point to the create-repo skill and keep the series in the
   current repo until it does (the format's § A repo not yet created).
2. **The item.** In a repo with a work-item store, resolve or add the foundation item,
   the umbrella U, tag and ref only, with `$WI` the command the `dev-cycle` skill's
   `references/bindings.md` § Store snippet prints:

   ```bash
   $WI add "Foundation: <project>" -t epic --tag foundation-phase --ref <series path> --json
   ```

   A resolved item is converted instead, `$WI set <id> tags <its tags>,foundation-phase`
   and, when it lacks the ref, `$WI set <id> refs <its refs>,<series path>`
   (`references/state.md` § The work item). Neither writes a `foundation <slug>:` line.
   `$WI claim` it (standalone only). On
   `no wi found`, `work-items` is not installed: run no `wi` command and run as without a
   store (the series holds the run, its holds and the features), and the Report adds
   `item not filed: work-items is not installed`.
3. **The series.** A new slug (kebab-case, 2–5 words, what the project is), or an existing
   foundation series to resume. Nothing is written until the first serial.
4. **The mode**: `new`, `retrofit` (`references/retrofit.md`) or `resume`.
5. **The size**: `full` (discovery and three phases, four gates, G0 to G3) or `lite` (one
   serial, one gate, the core artifacts only), from the flags, else proposed with a reason
   and confirmed.
6. **What exists.** Read `CLAIM.md`, `CLAUDE.md`, `README.md`, `docs/` and any prior series.
   Quote the operator's words verbatim, and list what is stated against what is inferred.
7. **Where the docs live**, asked once per repo (`references/state.md` § Landing).
8. **The spike list**, proposed and confirmed with the size: in a full run the prior-art
   spike (has anyone built this, or most of it: build, extend or adopt) always, skipped only
   on the operator's word, which the first serial records as its waiver; then each other
   spike, a question whose answer could change whether or what to build. Each spike's
   research intensity is proposed with it. A lite run offers discovery, and runs it only on
   a yes.
9. **Pre-filed features.** With a store, find the open items filed before the run that fall
   in the project's scope; park the ones the rules allow unasked, ask about the rest in the
   Frame question, and park each yes as provisional, to be reconciled at gate G3
   (`references/state.md` § Provisional features).

With a store, a full run files its phase items at the Frame's answer
(`references/state.md` § The work item, The phase items), as the `dev-cycle` skill's
foundation loop does, so the session claims each one as it starts that phase.

The Frame's answers are written down with the first serial, `00_initial.md`, never before
it, so a run that stops earlier takes the Frame again (`references/state.md` § Finding the
place, row 0).

## Step 1 — Discovery

Run the spikes the Frame confirmed, the prior-art spike first. Each is one of:

- **A research run**: the research plugin's `research` skill with `--shape report --to
  <series>/research/<spike>.md`, and standalone `--item <the foundation item>`. Standalone,
  the research skill's own intensity ask governs a deeper run. Under an orchestrator the
  spikes run inside the planner, a sub-agent, so the research plugin's `research` skill's
  `references/intensity-and-routing.md` § Which item rule 1 applies: the run files nothing
  and writes its own record, whatever `--item` names; and a run started from an Agent-tool
  prompt is quick unless the brief cites a recorded operator answer that sets its
  intensity. With no such answer the spikes run quick, and a spike the planner judges thin
  is an Open Question for the G0 decision ("run it deeper?").
- **`deep-investigation`**, when the landscape itself is the question.
- **A Probe-ahead spike item** (`references/moves.md`), when only building can answer it.
  Under an orchestrator it is not filed: it is an Open Question naming the spike, for the
  G0 decision.

Each spike's result follows the Spike result and Prior art templates
(`references/artifacts.md`), every finding sourced, with the intensity it ran at and
whether that was the operator's answer or the default. The prompt list's prior-art round
runs (`references/prompt-list.md` § Prior-art round). Findings are evidence, never an
artifact of their own. End with a build, extend or adopt recommendation and its reason,
naming the candidate for extend or adopt.

**In a full run**, write `00_initial.md` (the frame and the discovery, or the operator's
recorded waiver; `references/state.md` § The series) and regenerate `INDEX.md` with its
Foundation block. With it, standalone with a store, write the foundation line:
`$WI note <id> -- "foundation <slug>: <umbrella | lite>"`, last, after filing the phase
items and setting U's deps (`references/state.md` § The work item). **A discovery run after the first serial** (an older series that took the offer, or
a retrofit whose gap decision asked for it) never writes a second `00_initial.md`: it
writes `NN_discovery.md` at the next free number, and the phase table's Serial cell names
it (`references/state.md` § Older series).

**In a full run with discovery not waived**, then **gate G0** (§ The gates), which is
always the operator's. Its answer is recorded on the `G0 passed` line: build, extend
<what> or adopt <what>. **Adopt** ends the run: nothing further is drafted, and the item is
closed as `references/state.md` § The work item, After an adopt, says. Requirements does
not start before gate G0 passes. **With discovery waived**, `00_initial.md` records the
operator's waiver, the block's discovery row reads `skipped (waived <YYYY-MM-DD>)`, and
requirements follows with no gate G0.

**In a lite run**, discovery, when the Frame took it, runs inside the `all` phase: its
results go in `00_initial.md` with the rest, G0's lines join the one gate's checklist at
gate G3, and its answer is the suffix on the `G3 passed` line. A lite run writes
`00_initial.md`, its Foundation block and the foundation line once, at the end of the `all`
phase, with or without discovery.

## Step 2 — Requirements

**In a lite run**, Steps 2–4 draft into the `all` phase: no serial, block or gate until its
end, when `00_initial.md` is written once and the one gate runs. Each step's Write
sentence below is a full run's.

Open by reading the discovery serial and the G0 answer: build, extend or adopt enters
phase 1 as a constraint `C<n>` with source `gate G0`. Read each provisional feature as a
source: operator words in it are quoted with the source `item <id>`
(`references/state.md` § Provisional features). Draft the phase-1 artifacts: intent,
goals and non-goals, requirements, quality scenarios, constraints, glossary, scope and
context, held. Then question rounds: at most five questions a round, ranked by impact ×
uncertainty, each triaged first and each with a hold option, asked per the
`operator-interaction:decisions` skill when the session lists it, else as a numbered
list. Run the prompt list (`references/prompt-list.md`): it always runs. Loop until
the operator has nothing left to add, or holds the rest.

**Scope is the claim.** When `ownership:claim-md` is in the session's skill list, write or
propose the scope through it. Ask its answer mode who owns each aspect at the edge. When its
write mode asks for the split to be agreed first (a new claim, or a scope that spans several
repos), put that split proposal in this phase's question round, and ask for the draft only
after its answer. Ask its write mode for a shape-checked draft of the repo's `CLAIM.md`, built from the scope: the
areas, the `## Not ours` lines, a `## Boundaries` entry for each row of the neighbours
table, and `## Interfaces` naming each contract the repo will define, with its location;
an interface's terms (`references/moves.md` § The rows) are drafted at phase 2 and approved
at gate G2 (Step 3).
Ask it to classify the draft as substance or upkeep. The draft goes in the Scope and context
section, whole for a new claim, as its changed lines for a revision. A new claim, or a
substance change, is approved with gate G1 (in a lite run, with its one gate): the decision
shows the draft as the write mode shows it, and nothing is written before that answer. An
upkeep change is reported at G1, not asked, and the charter landing lands it with its
`(upkeep, reported)` Amendments line. The charter landing writes the file through the
write mode, with no second decision (`references/state.md` § Landing). Under an orchestrator, ask only for the
checked draft; the approval is the gate's. Without the skill, read `CLAIM.md` as a file and
propose the claim in the series, unchecked (§ Composition says what the result discloses).

**Research is optional per phase**: the research plugin's `research` skill (quick by
default) for a fact a requirement rests on, landing in `<series>/research/`;
`deep-investigation` when the landscape itself is the question. Without the research plugin
in the session, § Composition, Without research, applies.

Write the charter serial at the next free number (`NN_charter.md`, the charter draft;
`references/state.md` § The series), regenerate `INDEX.md` with its Foundation block, then
**gate G1** (§ The gates), then **land** the charter and `CLAIM.md`
(`references/state.md` § Landing).

## Step 3 — Architecture

Draft the phase-2 artifacts: context and containers, solution strategy, traceability,
contracts and the threat and privacy model (or their one-line skips), an ADR for each one-way
decision, risks with a spike for each H risk the design cannot retire. Research for a vendor
or protocol fact; a probe-ahead spike for a risk only building answers. Draft the terms of
each interface the claim names as its `## Interfaces` lines; with `ownership:claim-md`
listed, through its write mode as in Step 2 (ask only for the checked changed lines and
their classification; the approval is gate G2's). The G2 decision shows those lines as the
write mode shows a revision, and nothing is written before that answer. Write the
architecture serial at the next free number (`NN_architecture.md`, `references/state.md`
§ The series), regenerate the index, then **gate G2**, then **land** the architecture docs
and ADRs (`references/state.md` § Landing).

## Step 4 — Phased plan

Features with acceptance traced to ids, a test plan and deps, a walking skeleton first. A roadmap when there is more than one horizon; the factored-out
table; the Provisional reconciliation table, one outcome per provisional feature (reshape,
replace or drop). Write the plan serial (`NN_plan.md`) with an **Implementation
Approach** holding the Features table, so `implement` and `dev-cycle` accept the series; its filing columns make
it the item set gate G3 reviews and the filing files (`references/artifacts.md`
§ Templates, The filing columns). Regenerate the index, then
**gate G3**.

## Step 5 — File the work

After the operator approves gate G3, record its `G3 passed` line in the Foundation block;
a lite run then lands its docs (`references/state.md` § Landing); then, with a store, file
exactly the approved table's rows (`references/state.md` § The work item, The approved
table), each `reshape <id>` row changing its item in place and each replaced or dropped
provisional feature closed, groom the ones a hold blocks, file the factored-out aspects
still unfiled, run the filing check, and close the foundation item, exactly as `references/state.md` § The work
item says. Without a store, or with `no wi found`, the
Report lists the features to file.

## Step 6 — Report

```
## foundation complete

**Series:** <slug> (<size>, <mode>)
**Gates:** G0 <approved date> — <build | extend <what> | adopt <what>> | skipped (<why>) · G1 <approved date> · G2 <approved date | reported> · G3 <approved date>
**Held:** <n, each with what needs it | none>
**Factored out:** <aspect → item, each | none>
**Items:** <U> (umbrella) · <each phase item, its kind and status> | none (no store)
**Landed:** <each Landed line: charter, architecture, docs or reopen <what>, with its merge sha; or deferred or carried> | none yet
**Filed:** <F1 … Fn as items | listed for filing>
**Provisional:** <n reshaped, n replaced, n dropped; each `reshape needs a hand edit (item <id>)`, `reshaped, left parked` and `not run` line | left parked (adopted) | none>
**Pending:** <each `revised, reshape pending` and `removed, drop pending (item <id>)` row a reopen left, store-less `removed, drop pending` | none>

Next:
- /dev-flow:dev-cycle <the walking skeleton's item>
```

**Awaiting a hand edit.** A run whose filing stopped at a reshape awaiting a hand edit
(`references/state.md` § Provisional features, Awaiting a hand edit) reports the same
shape under the heading `## foundation awaiting a hand edit`, its Provisional line naming
each `reshape needs a hand edit (item <id>)`, and its Next naming the hand edit, not a
build:

```
Next:
- hand-edit <each item awaiting>, as U's handoff says, then /dev-flow:foundation <slug>
```

A run that stops at a gate (decide later, an unattended run at gate G0) reports the same
shape with the gates not passed marked `open`, and its handoff names the next phase. An
adopted run reports its G0 line, names the adopted tool, files nothing, and its Next names
no build.

---

## The gates

Every gate has three parts, in order (`references/gates.md`):

1. **The exit checklist**, run by this session.
2. **A fresh review**: one `dev-flow:reviewer`, `model: opus`, that never saw the drafting,
   briefed with the phase's checklist and the bar (only what affects correctness or the
   stated requirements). The fix loop and its cap are the `dev-cycle` skill's
   `references/fix-loop.md` and its SKILL.md § Step 4.3; each revision is a new serial.
3. **The operator's approval**: gates G0 and G1 always (G0's answer is build, extend
   <what> or adopt <what>); gate G2 only for a one-way ADR or a change
   to the repo's `CLAIM.md` (the terms of an interface it names included), the rest
   reported; gate G3 always, showing the item set it files, with a short architecture
   summary when G2 was reported. One decision per gate: approve, approve with holds,
   revise, reopen an earlier phase, or decide later.

A gate after a reopen runs on the delta only. The lite size runs one gate: G3's checklist,
plus G1's lines for requirements, quality scenarios and inferred lines (and G0's lines when
discovery ran), and the operator's approval.

---

## Running unattended

The build decision and the requirements belong to the operator. An unattended run runs
discovery with every question held, writes `00_initial.md`, runs gate G0's checklist and
review, and stops at gate G0 with the approval asked as a `decision N:` line on the item
(or in the Report), never drafting requirements past it. A lite run stops after the
`all` phase's checklist and review, at its one gate, with the approval asked the same way.
It never approves a gate itself.

## Running under an orchestrator

When `dev-cycle` (its foundation plan variant) or `librarian-mode` dispatches this skill as
a sub-agent, it runs **one phase per dispatch**: the phase the brief names, at the Series
home the brief gives. The orchestrator owns git, the work item, the review and every dialog.
Run as the `investigate` skill's `references/run-modes.md` § Running under an orchestrator
says, with these changes:

- Write only the phase's serial and the regenerated `INDEX.md`, with its Foundation block,
  at the Series home, and at discovery the spike reports under `<series>/research/`. Run
  the exit checklist; dispatch no reviewer (the orchestrator's plan review is the gate's
  review).
- Ask nothing. Each question you would ask is an Open Question marked blocking or not;
  the prompt list still runs, its unanswered prompts held.
- Discovery's spikes run as § Step 1 says under an orchestrator: quick unless the brief
  cites the operator's recorded answer for their intensity, and a Probe-ahead spike is an
  Open Question, never a filed item.
- The run's record is the umbrella's, U's item body: the orchestrator files and closes the
  phase items, parks the provisional features, raises each gate decision on its phase item,
  and writes the phase items' and the provisional features' ids into the brief; fill each
  phase row's Item cell and the block's Provisional list from it, and carry the block's
  `Driver:` field.
- From the second phase on, the brief carries the previous gate's verdict, its `CLEAR`
  round, and whether it was approved (with the answer and its decision ref) or reported;
  record them in the serial's Confirmed Assumptions and in that gate's row of the
  Foundation block. The orchestrator writes each gate's Gates passed line itself (ending
  ` after <reopen serial>` for a gate a reopen re-ran), the Landed lines and a carried
  gate's Gate cell — its only writes in the series;
  carry both lists forward whole (`references/state.md` § The
  Foundation block).
- Fill the Foundation block's Operator cell for this gate (`references/gates.md` § 3), so
  the orchestrator knows whether to ask.
- A fix round, or a reopen the brief names, is a new serial with a `Supersedes` block.

Return `STATUS`, `SERIES` (absolute path), `OPEN QUESTIONS` (each blocking or not),
`DEVIATIONS`.

## Composition

`investigate` owns the series format and the open-question triage; the research plugin's
`research` and `deep-investigation` feed a phase; `dev-cycle` reviews each gate under an orchestrator and
builds each feature; the `operator-interaction:decisions` skill, when loaded, shapes every
question and gate decision; the `work-items` skill carries the item, holds and features.
Each is used by pointer, nothing copied. The `ownership:claim-md` skill, when listed,
writes or proposes the scope and answers who owns what (§ Step 2); gate G2 checks the
contracts against the claim's `## Boundaries` and `## Interfaces`.

**Without claim-md.** No claim skill is required: `CLAIM.md` is read and proposed as a
file, in the series. When a run wrote or proposed a claim that way, its result says so in
one clause: "claim not checked: no claim tool". In place of that clause, a top-level run
gives this line once per session, never in a sub-agent or under an orchestrator's brief
(there, the clause alone, in `DEVIATIONS`), and never when
`echo "${KMACMCFARLANE_NO_PEER_HINTS-}"` prints `1` or a comma list naming `ownership`:

```text
dev-flow: the claim is proposed in the series, unchecked. ownership adds a shape-checked claim and who-owns-what answers from it: /plugin install ownership@kmacmcfarlane (one-time tip; KMACMCFARLANE_NO_PEER_HINTS=1 hides these)
```

No marker is kept.

**Without research.** No research plugin is required: discovery's spikes, and any phase's
fact, are looked up in-session per the `investigate` skill's
`references/external-research.md`, each finding marked `unverified (research not run)`.
When a run did that, its result says so in one clause: "research not run: no research
plugin". In place of that clause, a top-level run gives this line once per session, never
in a sub-agent or under an orchestrator's brief (there, the clause alone, in
`DEVIATIONS`), and never when `echo "${KMACMCFARLANE_NO_PEER_HINTS-}"` prints `1` or a
comma list naming `research`:

```text
dev-flow: discovery and phase facts were looked up in-session, unverified. research adds sourced findings checked by a verifier: /plugin install research@kmacmcfarlane (one-time tip; KMACMCFARLANE_NO_PEER_HINTS=1 hides these)
```

No marker is kept.
