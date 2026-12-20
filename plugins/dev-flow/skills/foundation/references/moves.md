# Moves

Loaded from `foundation` when a move is taken. SKILL.md carries the moves table; this file
holds the full rows and the reopen procedure. A move is named and recorded, never an
exception handled in passing: a later phase never edits an earlier serial (the series is
append-only) and never absorbs a requirement change silently. That is the failure the
moves exist to prevent: a requirement change travelling as a plan fix, so that each review
round finds its next consequence.

## The rows

| Move | When | What is recorded, and where | Effect on gates |
|---|---|---|---|
| **Raise** | any phase, any time a question appears; a reopen found in a feature's build is raised by the build (below) | triaged as the `investigate` skill's `references/open-question-sweep.md` triages: verifiable → verified now; a decision → asked; external → an Open Question with its owner and whether it blocks | none by itself |
| **Answer locally** | the answer touches no phase-1 or phase-2 artifact | in the current phase's serial (Confirmed Assumptions) | none |
| **Reopen architecture** | the answer changes any phase-2 artifact (an ADR, a contract, the terms of an interface the claim names, the threat and privacy model, context and containers, the strategy or traceability, a risk) and no phase-1 artifact | a serial `NN_reopen-<what>.md`: `Supersedes` names the changed artifact; a superseding ADR when an ADR changes; an impact list (the features, contracts and other phase-2 artifacts it touches) | gate G2 re-runs on the delta; the operator approves any one-way ADR change and any change to an interface's terms; gate G3 re-runs only for the features the impact list names |
| **Reopen requirements** | the answer adds or changes any phase-1 artifact (the intent, a goal or non-goal, a requirement, a quality scenario, a constraint, a glossary meaning, the claim or the neighbours table, except an interface's terms) | a serial `NN_reopen-<what>.md`: `Supersedes` names the changed requirement; an impact list read off the traceability table (the ADRs, contracts and features it touches); the touched artifacts revised in the same serial or the next | gate G1 re-runs on the delta only, and the operator approves the change; G2 and G3 re-run only for what the impact list names |
| **Hold** | a question the current phase does not need | a Held row: question, needed by, owner; with a store, a `decision N:` line on the foundation item, the umbrella U (never on a phase item, which holds only its gate's decision), so `wi needs-input` lists it | a gate passes with holds when nothing it approves depends on one (the reviewer checks this). The wake is the phase or feature named in "needed by"; a feature filed with a hold on it is put to `wi groom` until the hold is answered |
| **Factor out** | an aspect with its own aim, another repo's claim, or a later horizon | a non-goal or a Later row; a follow-up work item (`--parent` the foundation item, or `--ref` the series); the seam kept for it, as a constraint | none; the seam is checked at gate G2 |
| **Probe ahead** | a risk or held question only building can answer, or data that must start accruing now because it cannot be rebuilt later | a timeboxed spike as its own work item (`-t spike --parent <U>`, untagged: it is no phase item); its result recorded as evidence in the phase that needed it. A probe that ships freezes its contract on purpose, with an ADR | none; never a substitute for a gate |
| **Re-size** | the problem is bigger or smaller than the size chosen | one line in Confirmed Assumptions; lite → full splits the next serial into phases, files the remaining phase items (`references/state.md` § The work item) and writes U's foundation line `umbrella`; full → lite drops each phase item not started, after a note naming the re-size, and writes U's line `lite` | the new size's gates apply from here |

The three answer tiers partition the artifacts of `references/artifacts.md`: an answer that
touches a phase-1 artifact reopens requirements; one that touches a phase-2 artifact and no
phase-1 one reopens architecture; one that touches neither is answered locally. Phase-3
artifacts (features, roadmap, factored out) are revised inside the plan phase, or through
gate G3's re-run. The tier is set by the artifact the answer touches, never by a judgement
of how big the change feels.

**Discovery is evidence, not an artifact.** Discovery's findings are never revised as
artifacts. The G0 answer (build, extend <what> or adopt <what>) enters phase 1 as a
constraint `C<n>` with source `gate G0`, so an answer that changes it reopens requirements
by the partition above. A discovery question raised after gate G0 is a Raise, answered by a
Probe-ahead spike.

**An interface's terms are a phase-2 artifact.** The claim's `## Interfaces` is split between
two phases: phase 1 names each contract the repo defines, its location and its defining
side; its terms (what the contract guarantees: everything the `ownership:claim-md` skill's
format lists for an interface beyond its location, privacy included) are part of that
contract, designed at phase 2 and approved at gate G2 (`references/gates.md` § 3). This is a
reclassification of the artifact, not a judgement call, so the partition above holds: adding
a contract, removing one or moving its defining side reopens requirements; filling or
changing the terms of an interface the claim already names reopens architecture, and that G2
re-run comes to the operator, since the terms are claim substance. The Data contracts
artifact and the claim's `## Interfaces` lines carry the same terms: a change to either is a
change to the terms, and its reopen serial revises both.

## The reopen procedure

1. **Name the trigger.** The answer, its source (the operator and the date, a probe's
   result, a review finding), and the artifact it touches, which sets the tier.
2. **Read the impact off the traceability table.** For a requirement or quality scenario,
   every mechanism, ADR, contract and feature its row reaches; for a phase-2 artifact,
   every feature and contract that cites it. That list is the impact list; it also names
   every feature row the reopen adds, one added only at the G3 re-run included. A reopen
   with a held gate (`references/gates.md` § 3, (d)) names only gates before it: the held
   phase's artifacts and later ones are revised in U's fresh pass, not here.
3. **File the reopen** with a store, as its own item claimed at once by its filer
   (`references/state.md` § The work item, A reopen): it runs in its own record, and its
   impact list never names the held gate or any later gate: those stay U's, re-run by
   U's own run when the reopen closes (`references/gates.md` § 3, (d)).
4. **Write the reopen serial** at the next free number: `NN_reopen-<what>.md`, its
   `Supersedes` block naming each changed artifact by serial, section and id, then the
   change, then the impact list. Revise the touched artifacts in the same serial, or in the
   next when the revision is large. An ADR is never edited: a new ADR supersedes it, and the
   old one's Status line is restated as superseded in the new serial. The `INDEX.md`
   regenerated with it marks the gate it re-runs, and every later gate its impact list
   names, `re-run after <this serial>` in that gate's row — never the held gate or a
   later one (`references/state.md` § The
   Foundation block).
5. **Re-run the gate on the delta.** The reviewer gets the reopen serial and the impact
   list, not the whole phase (`references/gates.md` § 2). The operator approves per the
   gate's rule; a requirements reopen always comes to them.
6. **Re-run later gates only for what the impact list names.** A later gate already passed
   stays passed for everything the list leaves out.
7. **Regenerate `INDEX.md`**, its Foundation block naming the reopen and the gates it
   re-ran (`references/state.md`).
8. **Re-land the docs it touched** through its own record, once its re-run gates pass
   (`references/state.md` § Reopens, R2): a reopen re-lands, never a feature.

A reopen after gate G3, once features are filed, is the same procedure; the features its
impact list names are the ones to revise: its own record files the new ones after its
landing and names the revised ones for a reshape (`references/state.md` § The work item,
After a later reopen), so the landed docs follow.
A reopen found inside a feature's build is raised by the build: under a foundation,
`dev-cycle`'s implementer and reviewer briefs report it as a `REOPEN:` line, never a fix,
and its orchestrator, or a librarian through its channel, raises it to the operator with the
reopen's gate (the `dev-cycle` skill's `references/bindings.md` § Decisions, A foundation
reopen). The operator or a session that sees one outside a build raises it by hand.

Under the claim convention, a change to the claim's substance, as the `ownership:claim-md`
skill's substance rule defines it, comes to the operator: a requirements reopen, except for
an interface's terms, which reopen architecture (above). Upkeep that changes no substance is
reported.
