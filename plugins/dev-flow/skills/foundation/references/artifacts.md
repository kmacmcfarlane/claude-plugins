# Artifacts

Loaded from `foundation` before drafting any phase. Each artifact is one page or less.
**Core** artifacts are written in every full run. **Conditional** ones have a trigger;
skipping one is a recorded one-line choice in the serial ("no data leaves the process: no
contracts"), never a silent omission.

## The set

| Artifact | Class | Phase | Minimal form |
|---|---|---|---|
| Prior art | core in a full run, unless the operator waived it | 0 | candidate, what it covers against the stated wants, gaps, licence, maintenance, fit verdict; then the build, extend or adopt recommendation with its reason |
| Spike result | core, one per spike the Frame named | 0 | question, where it looked, candidates, findings with their sources, the intensity it ran at, answer |
| Intent | core | 1 | 3–5 lines; the operator's words quoted, every inferred line marked `(inferred)` |
| Goals and non-goals | core | 1 | `G<n>` one-liners with their source; `NG<n>`: something that could reasonably be a goal and was chosen not to be, with why |
| Requirements | core | 1 | `R<n>` one-liners, each tracing to a goal; EARS phrasing ("When <trigger>, <system> shall <response>") optional |
| Quality scenarios | core | 1 | the top 3–5, prioritised: quality, stimulus (with its source and environment), response, measure |
| Constraints | core | 1 | `C<n>`: the constraint and who or what imposes it |
| Glossary | core when non-empty | 1 | terms used in two senses, or that collide with a neighbour's: term, meaning, not to be confused with |
| Scope and context | core | 1 | the repo's `CLAIM.md` (written or proposed through the `ownership:claim-md` skill when the session lists it, else proposed as a file, unchecked) plus a neighbours table: neighbour, interface, direction, which side defines it |
| Context and containers | core | 2 | a table or a small text diagram; containers only when there are several deployables |
| Solution strategy and traceability | core | 2 | 5–10 bullets, then a table mapping each quality scenario and requirement to the mechanism that meets it |
| ADRs | core, one-way calls only | 2 | Title, Status, Context, Decision, Alternatives considered, Consequences; kept, superseded by a later one; a landed file's one edit is its Status line, marked superseded |
| Risks and spikes | core | 2 | `K<n>`: risk, likelihood and impact (H/M/L), the mitigation or the spike that retires it |
| Data contracts | conditional: the system publishes data or an API others read | 2 | contract, producer, consumers, versioning and compatibility rule |
| Threat and privacy model | conditional: a trust boundary, credentials, personal or account data | 2 | the four threat-modelling questions as headings (what are we working on, what can go wrong, what are we going to do about it, did we do a good job); a pass over LINDDUN's seven privacy categories |
| Features | core | 3 | `F<n>`: requirements served, acceptance, test plan, deps, horizon, and the filing columns (action, title, name, type, priority); a walking skeleton first |
| Provisional reconciliation | core when the block lists provisional features | 3 | one row per provisional item: its outcome (reshape, replace or drop), the `F<n>` rows it goes into, why |
| Roadmap | conditional: more than one horizon | 3 | Now / Next / Later, no dates |
| Test strategy | folded into Features | 3 | one paragraph of levels, then a test plan per feature |
| Factored out | core when non-empty | any | aspect, where it went (an item), the seam kept for it |
| Held | core when non-empty | any | question, needed by (a phase or a feature), owner |

Phase-0 results are evidence, not artifacts a later phase revises: the G0 answer enters
phase 1 as a constraint `C<n>` with source `gate G0` (`references/moves.md`).

The ids are per series and never reused. `G<n>` ids name goals only; the four gates are
written "gate G0", "gate G1", "gate G2", "gate G3", or by name (the requirements gate), so
the two never read alike in prose.

A **one-way** decision is one that is costly to reverse once built on: a storage format, a
public name, a protocol, a boundary with another repo. It gets an ADR. A two-way decision
is a line in the strategy.

**The charter PRD.** The phase-1 artifacts, with the discovery outcome, are one document:
the charter, a product requirements document drafted as `NN_charter.md`, approved at gate
G1 and landed as `docs/charter.md` (§ Landing map). It holds no architecture
(`references/gates.md`, gate G1).

**Folded or skipped:** a design doc or RFC (the architecture serial is the design doc), full arc42 (the
skeleton above covers its §§ 1–4 and 9–12), C4's component and code levels, and dated
roadmaps. Product-management artifacts with no agent use (market requirements, pricing,
launch plans) are out of scope.

## Templates

Phase 0, in the first serial (`00_initial.md`), after the frame; a late discovery in
`NN_discovery.md`:

```markdown
## Discovery
Spikes: <the list the Frame confirmed> | waived by the operator <YYYY-MM-DD>

### Prior art
Searched: <where: registries, code hosts, the operator's pointers>
| Candidate | Covers (against the stated wants) | Gaps | Licence | Maintenance | Fit | Sources |
|---|---|---|---|---|---|---|
Recommendation: <build | extend <candidate> | adopt <candidate>> — <reason>
Intensity: <quick | standard | deep | exhaustive> — <operator answer <ref> | default>

### Spike: <question>
Looked: <where>
Candidates: <…>
Findings: <each with its source: a research report under research/, or "unverified (research not run)">
Intensity: <…> — <operator answer <ref> | default>
Answer: <…>
```

Phase 1, in the charter serial (`NN_charter.md`; lite: `00_initial.md`):

```markdown
## Intent
<3-5 lines. Quote the operator; mark each inferred line "(inferred)".>

## Goals
- G1 <goal> — operator <YYYY-MM-DD> | inferred
## Non-goals
- NG1 <something that could reasonably be a goal> — <why not>

## Requirements
| Id | Requirement | Goal | Source |
|---|---|---|---|
| R1 | When <trigger>, <system> shall <response>. | G1 | operator <date> |

## Quality scenarios
| Id | Quality | Stimulus (source, environment) | Response | Measure | Priority |
|---|---|---|---|---|---|
| Q1 | modifiability | a second agent harness is added (maintainer, after release) | a new adapter, no data migration | 0 schema majors bumped | 1 |

## Constraints
| Id | Constraint | Imposed by |
|---|---|---|

## Glossary
| Term | Means | Not to be confused with |
|---|---|---|

## Scope and context
Claim: CLAIM.md — <approved <date> | proposed | proposed, unchecked (no claim tool)>
| Neighbour | Interface | Direction | Defined by |
|---|---|---|---|

## Held
| # | Question | Needed by | Owner |
|---|---|---|---|
```

Phase 2, in the architecture serial (`NN_architecture.md`):

```markdown
## Context and containers
## Solution strategy
## Traceability
| Scenario or requirement | Mechanism | Where |
|---|---|---|
## Contracts            (or one line: why none)
## Threat and privacy   (or one line: why none)
## Decisions            (one line per ADR: id, title, one-way or not)
## Risks
| Id | Risk | L/I | Mitigation or spike |
|---|---|---|---|
```

One ADR per one-way decision, in the architecture serial under `## Decisions`, each in this
shape (the architecture landing copies each to `docs/adr/NNNN-<title>.md`, § Landing map):

```markdown
# ADR-<nnnn>: <short noun phrase>
Status: proposed | accepted <YYYY-MM-DD> | superseded by ADR-<nnnn>
## Context
## Decision
## Alternatives considered
## Consequences
```

Phase 3, in the plan serial (`NN_plan.md`), under its `Implementation Approach`:

```markdown
## Features
| Id | Feature | Serves | Acceptance | Test plan | Deps | Horizon | Action | Title | Name | Type | Priority |
|---|---|---|---|---|---|---|---|---|---|---|---|
| F1 | walking skeleton: <thinnest end-to-end slice> | R1, Q1 | … | … | — | now | add | <item title> | <short name> | feature | 1 |
## Provisional reconciliation   (or one line: no provisional features)
| Item | Outcome | Into | Why |
|---|---|---|---|
| 5e6f | reshape | F2 | its want is R3 |
## Factored out
| Aspect | Went to | Seam kept |
|---|---|---|
```

The Provisional reconciliation table gives each item in the block's Provisional list one
**Outcome**, `reshape`, `replace` or `drop`; **Into** names the `F<n>` row a reshape keeps
it as, or the rows a replace becomes (`—` for a drop); **Why** is one line
(`references/state.md` § Provisional features).

The walking skeleton is always the first feature. The docs are not a feature: they land
after gates G1 and G2 (§ Landing map).

**The filing columns** make the Features table the item set gate G3 reviews and approves:
each row is one item, filed exactly as written (`references/state.md` § The work item,
After gate G3 is approved, step 2), and no item is filed outside it. **Action** is `add`,
or `reshape <id>` for a provisional item the row keeps, or at a G3 re-run for a revised
row's own item, written in the reopen's serial, changed in place and never filed twice
(`references/state.md` § Provisional features).
**Title** is the item's title, 1–120 characters; **Name** its short display name, at most
40; **Type** one of the store's item types (`feature` for most rows); **Priority** 0
(highest) to 4. **Deps** names each dependency as an earlier row's `F<n>` or an existing
item's id. The item's description is built from the row at filing: its Acceptance with
its ids, then `test plan: <series path> § Features, F<n>`.

Each serial still follows the series format's standard outline (Summary, Confirmed
Assumptions, Risk Assessment, Open Questions and the rest, per the `investigate` skill's
`references/investigation-format.md`); the artifacts above are sections inside it, placed
after Existing Architecture (or after Summary when nothing exists yet).

## Landing map

Each landing renders its docs from the approved serials, every `Supersedes` applied, and
changes nothing else (`references/state.md` § Landing):

| Landing | When | Docs | From |
|---|---|---|---|
| charter | after gate G1 | `docs/charter.md`: Intent; Prior art and the build decision; Goals and non-goals; Requirements; Quality scenarios; Constraints; Glossary; Scope and context, pointing at `CLAIM.md`. And `CLAIM.md` (`references/state.md` § Landing) | the discovery and charter serials |
| architecture | after gate G2 | `docs/architecture.md`: Context and containers; Solution strategy; Traceability; Contracts; Threat and privacy; Risks. And one `docs/adr/NNNN-<title>.md` per ADR, Status `accepted <G2 date>`, and the approved interface terms in `CLAIM.md` | the architecture serial |
| lite (`docs`) | after its one gate | both rows above | `00_initial.md` |
| a reopen's | after its re-run gates (`references/state.md` § Reopens, R2) | the landed docs it touched; a superseding ADR in a new file | the reopen serial over the series it revises |

A landed ADR file is never edited but for one line: its Status line, marked `superseded by
ADR-<nnnn>`. A superseding ADR gets a new file, which names the ADR it supersedes.
