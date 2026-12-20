# State across sessions

Loaded from `foundation` at Frame (to resume) and whenever a serial, the index, the item or
the landed docs are written. The skill keeps no state of its own: no hooks, no settings, no
directory outside the series, the work item and the repo's own docs.

| Layer | Holds | Read by |
|---|---|---|
| **The series** | one serial per phase pass, append-only; `INDEX.md` regenerated with a Foundation block, which records each gate's passing | a resumed session, which reads the whole series as the format requires; `dev-cycle` and `implement` for the plan serial |
| **The work items** (when a store exists) | the umbrella U, the foundation item: its handoff (`doing`, `next`), the run's record under `dev-cycle`, and the holds as `decision N:` / `answer N:` lines; a visible phase item per phase under it, chained by deps, each holding its gate's decision (a second source for gate status: they stay behind when the series moves to another repo); factored-out aspects and the plan's features as items with `--parent` U and real deps (§ The work item) | `wi prime`, `wi needs-input`, the `work-review` skill |
| **The repo's docs** | the current view, landed from the approved serials after gates G1 and G2 (lite: its one gate) and after each reopen that touched them (§ Landing) | every later session; humans |

The serials keep how understanding changed; the landed docs show the current rationale as
if it had been reached in order. The docs are written only by a landing (§ Landing), a
reviewed `dev-cycle` build, so they lag the series only between a gate and its landing, and
while a reopen is in flight: when the two disagree, the series wins.

## The series

The format is the series format, owned by the `investigate` skill's
`references/investigation-format.md` (its § Foundation series names these serials and the
block). Read it before writing anything. The series lives at
`.claude-sandbox/investigations/<slug>/`, or at the Series home an orchestrator gives.

| Serial | Phase | Written at |
|---|---|---|
| `00_initial.md` | frame and discovery (the spikes' results, or the operator's recorded waiver) | phase 0 (lite: the frame, discovery when it ran, and all three phases) |
| `NN_discovery.md` | discovery run after the first serial (an older series that took the offer, or a retrofit that asked for it) | phase 0, late; never a second `00_initial.md` |
| `NN_charter.md` | requirements: the charter draft | phase 1 |
| `NN_architecture.md` | architecture | phase 2 |
| `NN_plan.md` | the phased plan, with `Implementation Approach` | phase 3 |
| `NN_reopen-<what>.md` | a reopen | any time after the phase it reopens |
| `NN_<what>.md` | a gate's fix round: the revision the review asked for | inside a gate |

Each serial takes the next free number: with no fix rounds the charter is
`01_charter.md`, the architecture serial `02_architecture.md` and the plan `03_plan.md`, and
a fix round at gate G1 makes the architecture serial `03_architecture.md`. The name, not the
number, says which phase a serial is, and a reader finds a phase's serial from the phase
table's Serial cell, never from its name: an older series keeps its requirements in
`00_initial.md` (§ Older series).

A spike run through the research plugin lands its report in `<series>/research/<spike>.md`;
the discovery serial cites it.

**Implementation Approach** appears only in the plan serial. `implement` and dev-cycle's
build refuse a series with none, so they refuse a foundation series before gate G3: that is
the guard. Its landings are the one exception, each with its own brief (§ Landing). No phase-1 or phase-2 serial carries a placeholder section.

## The Foundation block

`INDEX.md`, regenerated wholesale on every pass, carries this block after its TOC:

```markdown
## Foundation

Size: full | lite · Mode: new | retrofit · Item: <wi id | none>[ (was <old-repo>:<id>)] · Driver: dev-cycle | session

| Phase | Serial | Gate | Operator | Approved | Item |
|---|---|---|---|---|---|
| discovery | 00_initial.md | G0 CLEAR round 1 | needed | 2026-10-08 | ab12 |
| requirements | 01_charter.md | G1 CLEAR round 2 | needed | 2026-10-09 | cd34 |
| architecture | 02_architecture.md | G2 in review | reported (no one-way ADR, no claim change) | — | ef56 |
| plan | — | not started | needed | — | 7890 |

### Gates passed
- G0 passed 2026-10-08 (claude-plugins#194) — build
- G1 passed 2026-10-09 (claude-plugins#195)

### Landed
- charter landed 2026-10-10 (3f2a9c1)

### Held
| # | Question | Needed by | Owner |
|---|---|---|---|

### Factored out
| Aspect | Went to | Seam kept |
|---|---|---|

### Provisional
- 5e6f parked 2026-10-08
```

- **Gate**: `not started`, `in review`, `CLEAR round <n>`, `carried at review <n>` (a gate
  whose phase pair carried its open findings at its `<n>`th counted review, the `dev-cycle`
  skill's foundation bullet, rule 4), `re-run after <reopen serial>`, `skipped (<why>)` (the discovery row only: `skipped (waived <YYYY-MM-DD>)` on the
  operator's word, `skipped (run began before discovery)` for an older series, or
  `skipped (retrofit)`), or `retrofit` (a retrofit's gap decisions are still open,
  `references/retrofit.md`).
- **Operator**: `needed` or `reported`, per `references/gates.md` § 3; for gate G2, the
  reason when it is `needed` (the one-way ADR's id, `claim: interface terms`, the claim
  change).
- **Approved**: the date the operator approved, or `—`.
- **A carried gate** passes only by an approval, (a) or (b), never `reported`; its Operator
  cell keeps its value, and the approval is its line's ref. Under an orchestrator the
  orchestrator writes its Gate cell when it raises that gate's decision.
- **Item**: the phase item's id (§ The work item), or `—` with no store. A series written
  before the column existed has none (§ Older series).
- **Driver**: `dev-cycle` while the `dev-cycle` skill's foundation loop runs the phases,
  `session` while a standalone foundation session drafts them with the operator; the
  writer of the next serial rewrites it. A wrong value only runs or skips the phase steps
  under the loop.
- **Gates passed** is the series' own record of each gate's passing, one line per pass,
  appended and never removed: `G<n> passed <YYYY-MM-DD> (<repo>#<N> | reported | in
  session)`. The ref is the decision that approved it as `<repo>#<N>` (the repo whose
  decision channel numbered it, so the ref still resolves after the series moves),
  `reported` for a gate G2 passed on its `CLEAR` alone, or `in session` for an approval
  with no numbered decision (no store, or an unnumbered channel). A gate that re-runs after
  a reopen gains a new line ending `after <reopen serial>`. Every regeneration of
  `INDEX.md` carries the list forward whole.
- **The G0 line carries the answer**: `G0 passed <YYYY-MM-DD> (<repo>#<N> | in session) —
  <build | extend <what> | adopt <what>>`. G0 is never `reported`. A lite run whose
  discovery ran carries the same suffix on its `G3 passed` line. A line ending
  `— adopt <what>` ends the run (§ Finding the place).
- **Who writes the line.** A standalone run writes it as soon as it records the approval
  (or, for a reported G2, the `CLEAR`), regenerating `INDEX.md` then rather than with the
  next serial. Under an orchestrator the orchestrator writes each gate's line itself, right
  after the approval (or a reported gate's `CLEAR`) and before any next dispatch, or with
  none to follow, as for a reopen's last re-run gate — its only writes in the series, with
  the Landed lines and a carried gate's Gate cell; the planner fills the gate's row. A gate a reopen re-ran gets its line ending
  ` after <reopen serial>`. For G3 that is step 1 of § The work item, After gate G3 is
  approved.
- **Landed** is the series' own record of each landing (§ Landing), appended and never
  removed, carried forward whole on every regeneration like Gates passed, one line per doc
  set:
  - `<charter | architecture | docs | reopen <what>> landed <YYYY-MM-DD> (<merge sha>)`:
    the landing merged; a landing that carried other doc sets writes one line for each set
    it landed. `docs` is a lite run's one landing.
  - `<charter | architecture | docs> landing deferred (<future repo> not created)`: the owning
    repo does not exist yet (§ Landing, A repo not yet created).
  - `<charter | architecture> landing carried (older series)`: a gate passed before
    landings existed (§ Older series, Landings).

  Each line is written by the `dev-cycle` skill's foundation loop: a `landed` line by its
  close (that skill's foundation bullet, rule 5), a `deferred` one by the landing step, or
  row 0's adopt path, while the series does not live in its owning repo (§ Landing, A repo
  not yet created), a `carried` one by row 0's adopt path. A `deferred` or `carried`
  line stays until a later `landed` line for the same doc set answers it.
- **What marks a gate passed.** A resumed session reads the series first: a gate is passed
  when the block's Gates passed list holds its line — and, when its row's Gate cell reads
  `re-run after <reopen serial>`, a line ending `after <that serial>`. A row whose Gate
  cell reads `re-run after <reopen serial>` is passed only by a line ending
  `after <that serial>`, or by that re-run's own `answer N:` line: no earlier line of it,
  no later gate's line, no Approved date, no earlier answer and no done foundation item
  passes it. The foundation
  item, when the session can see it, is a second source: a done foundation item, a gate's
  done phase item, or a gate approval's `answer N:` line (on the phase item that holds
  it), marks that gate passed too, and the session adds the missing
  line when it next regenerates `INDEX.md`. For a gate with neither, the table decides (it
  covers a series written before this list existed, and a pass whose line is not yet
  written): a gate is passed when it is `CLEAR` and its Operator cell is `reported`, or its
  Approved cell is a date. And a gate's line means every earlier gate passed, except a gate
  a reopen is re-running (above). A resume never re-runs a passed gate or re-files a
  feature already filed in this repo's store (a moved series past G3 files here, § The
  work item); a deliberate reopen is a move (`references/moves.md`).
- **Provisional** names each feature filed before the run that it parked to reconcile at
  gate G3, one line each, `<id> parked <YYYY-MM-DD>` (an item already parked: the date its
  key was noted), carried forward whole on every regeneration (§ Provisional features).
  Under an orchestrator the planner writes it from the ids its brief names.
- **Item**: the foundation item's id, or `none`. A reader takes the id from `Item:`'s first
  word; `(was …)` is a note, written when a moved series files under a new item here
  (§ The work item, A moved series past G3).
- **Moved from**: the note a moved series' `INDEX.md` carries under its provenance line
  (the `investigate` skill's `references/investigation-format.md`) is carried forward on
  every regeneration.
- Under an orchestrator the planner writes all of the block but the Gates passed and
  Landed lines (and a carried gate's Gate cell), the Item cells from the ids its brief names.
  From the second phase on, the brief carries the previous gate's verdict, its `CLEAR`
  round, and whether it was approved (with the answer, its date and its decision ref) or
  reported; the planner fills that gate's Gate, Operator and Approved cells from it, and
  carries the Gates passed and Landed lists forward whole.

**A lite run** has one row:

```markdown
| Phase | Serial | Gate | Operator | Approved | Item |
|---|---|---|---|---|---|
| all (lite) | 00_initial.md | G3 CLEAR round 1 | needed | — | — |
```

Its single gate is recorded in that row, and its pass as one `G3 passed` line (with the G0
suffix when discovery ran); Held and Factored out are as in a full run.

A series is a foundation series when its `INDEX.md` carries this block; `dev-cycle` reads
it to know which gate a `CLEAR` was for.

## Finding the place

A resumed standalone run reads its place from the series (the block's Gates passed lines
and its phase table) and, with a store, the foundation item and its phase items; the
`dev-cycle` skill's foundation loop reads the same table at every step (its rule 2), and
the step it names is the ref of that step's pair, `<U>:<step>`: a phase step's pair is a
plan pair, a landing step's a build pair (that skill's foundation bullet, rules 2 and 4).
The rows are read in order and the first match wins:

| # | Found | Place |
|---|---|---|
| 0 | the Frame not done: with a store, the foundation item carries no `foundation <slug>:` line, and the series' block holds no `G3 passed` line and no G0 line ending `— adopt` (a finished older series is left as it is); store-less, the series has no Foundation block and the run holds no Frame answer | the Frame; with a store it takes its **adopt path** when the series already has a Foundation block (an older series) or the store already holds this run's phase-shaped items (§ Older series, Adoption) |
| 1 | an open reopen of this series: with a store, an item tagged `foundation-phase` whose foundation line is `reopen <what>`, not done; store-less, a reopen is open while its record `<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md` exists, or an `NN_reopen-<what>.md` serial exists, and the series holds no `reopen <what> closed` line; or a phase-table row whose Gate reads `re-run after <reopen serial>`, with no Gates passed line ending `after <that serial>`, the held gate's row and later ones ignored (`references/gates.md` § 3, (d)) | that re-run, in the reopen's own record (§ Reopens): under `dev-cycle` U's loop ends here (its foundation bullet, rule 2), and standalone the session runs the reopen next |
| 2 | a `G0 passed` line, or a lite `G3 passed` line, ending `— adopt <what>` | finished (adopted): nothing runs; the Report names the adopted tool |
| 3 | lite, no `G3 passed` line | the `all` phase (discovery first when the Frame took it) |
| 4 | lite, `G3 passed`, the docs not resolved, or a `docs landing deferred` line with no `landed` line after it while the series lives in its owning repo (§ Landing, A repo not yet created) | land all docs: the landing step `docs` (§ Landing), on a moved series after its item is resolved here (A moved series, below) |
| 4a | lite, `G3 passed`, the foundation item not done, and an item awaiting a hand edit (§ Provisional features, Awaiting a hand edit) | awaiting a hand edit: nothing runs but U's handoff, rewritten from the test to name every item still awaiting (§ Provisional features, Awaiting a hand edit); the run ends there |
| 5 | lite, `G3 passed`, the foundation item not done | the filing, at its first step not done (§ The work item, A filing cut short), on a moved series after its item is resolved here (A moved series, below) |
| 6 | lite, the foundation item done | finished |
| 7 | full, an older series (its phase table has no `discovery` row) whose discovery offer is not answered | read discovery as `skipped (run began before discovery)` (§ Older series); go on |
| 8 | full, no `G0 passed` line, discovery not skipped | discovery |
| 9 | full, no `G1 passed` line | requirements |
| 10 | full, `G1 passed`, the charter not resolved | land the charter: the landing step `charter` (§ Landing) |
| 11 | full, no `G2 passed` line | architecture |
| 12 | full, `G2 passed`, the architecture docs not resolved | land the architecture docs: the landing step `architecture-docs` (§ Landing) |
| 13 | full, a `landing deferred` or `landing carried (older series)` line with no `landed` line after it for its doc set, and the series lives in its owning repo (§ Landing, A repo not yet created) | land the deferred docs: the landing step `deferred-docs` (§ Landing), on a moved series after its item is resolved here (A moved series, below) |
| 14 | full, no `G3 passed` line | plan |
| 14a | full, `G3 passed`, the foundation item not done, and an item awaiting a hand edit (§ Provisional features, Awaiting a hand edit) | awaiting a hand edit: nothing runs but U's handoff, rewritten from the test to name every item still awaiting (§ Provisional features, Awaiting a hand edit); the run ends there |
| 15 | full, `G3 passed`, the foundation item not done | the filing, at its first step not done (§ The work item, A filing cut short), on a moved series after its item is resolved here (A moved series, below) |
| 16 | full, the foundation item done | finished |

Rows keep their numbers; each landing row (4, 10, 12, 13) sits right after its gate's row,
and each waiting row (4a, 14a) right before its filing row.
Whether a gate's line counts is § The Foundation block's What marks a gate passed (a done
foundation item, or its approval's `answer N:` line, is a second source). With no store
there is no foundation item: rows 5 and 15 never match, and after a `G3 passed` line (lite:
and its docs landing) the run is finished, its Report listing the features to file (rows 6
and 16).

**Resolved** (rows 4, 10 and 12) means the doc set has a line in the block's Landed list:
`landed`, `landing deferred` or `landing carried (older series)`. A landing is also
resolved when its merge is on the base: the tip of its branch, `worktree-<U>-<step>`
(store-less `worktree-<slug>-<step>`), is the merged parent of a merge on the base, found
as the `dev-cycle` skill's `references/resume.md` § The reduction, MERGED, finds one; the
loop then runs that file's § The landing tail on the merge, which writes the missing
Landed line and closes. A `landed:` line in the record's current pair with no Landed line
yet is that skill's S2 on the pair, whose tail writes the line. A series whose plan holds
an `F0` (land the view) feature reads every landing resolved (§ Older series, Landings).

**A moved series.** Before any landing or filing row runs on a series moved here (its
`INDEX.md` carries a `Moved from` note) whose block's `Item:` names no item in this store
and no item here refs the series path (the test in § The work item, A moved series past
G3), its item is resolved here first. Past G3, that bullet's add. Before G3, U is added
the same way, tag and ref, its first note `carried from <old-repo>:<id>`:

```bash
$WI add "Foundation: <project>" -t epic --tag foundation-phase --ref <series path> --json
$WI note <U> -- "carried from <old-repo>:<id>"
```

and its phase items are left to row 0: U has no foundation line and the block no `G3
passed` line, so row 0's adopt path files them idempotently, writes the deferred or
carried lines and writes U's line last. Either way `INDEX.md` is regenerated with the new
`Item:`, and the run's record is that item's. Store-less there is no item: the step only
re-points the record, `<scratchpad>/dev-cycle/<slug>/record.md` in this repo.

**The adopt path** is the Frame's "file or adopt" taken on the adopt side, in this order:

1. **Raise only what is unrecorded.** With a Foundation block, no Frame decision is raised
   for what the block already records: the size (from its phase table), the docs home (its
   Confirmed Assumptions) and discovery (row 7's offer stands). With no block, the Frame
   decision is raised as usual, unless the record already holds the Frame's answer, and
   lists the items it will adopt.
2. **Adopt or file the phase items** for the phases still to run (§ Older series,
   Adoption). Adopted items keep their edges, statuses and claims, and get the foundation
   line before the tag. Items are filed idempotently, keyed on the foundation line. Then
   the provisional features are parked or recorded (§ Provisional features, At the Frame).
3. **Write the carried lines**: each passed gate G1 or G2 whose doc set has no line in the
   Landed list (a gate passed before landings existed) gets `<charter | architecture> landing carried (older
   series)` in the block's Landed list (§ Older series, Landings); while the series does
   not live in its owning repo (§ Landing, A repo not yet created), `<charter | architecture> landing deferred (<future repo> not created)`
   instead (§ Landing, A repo not yet created).
4. **Set U's deps**: `$WI set U deps <its deps>,<plan item>`.
5. **Write U's line last**, so a run that dies partway meets row 0 again and repeats the
   path without asking again.

**Only at a phase boundary.** The adopt path waits while U's record's current pair is an
older run's pair (its ref is not `<U>:<step>`) and that pair is **mid-phase**. Mid-phase
means any of the following, and this list is its one definition (the `dev-cycle` skill's
foundation bullet, rule 2, keeps any pair it holds for):

- PHASE `DISPATCH` or `RETURN` (the `dev-cycle` skill's `references/resume.md` § The
  reduction);
- a verdict that is not `CLEAR`;
- a phase pair's `CLEAR` at a gate the operator owes (its Operator cell `needed`, or after
  a carry) whose gate decision is not yet raised;
- a gate decision not yet answered;
- an answer not yet acted on: a revise or reopen answer whose dispatch or filing has not
  happened, or an approval whose `G<n> passed` line is not yet written;
- a pair written for a revise or a closed reopen, with no dispatch in it yet.

A landing pair is never mid-phase: it is resolved once its close has run or its Landed
line is written, and until then its own reduction (the `dev-cycle` skill's
`references/resume.md`, S7, S2 and S2b) resumes it.

While the wait holds, the loop keeps the older pair as the current step's pair, whatever
its ref, and writes no `<U>:<step>` pair. The pair runs as the foundation loop ran before
phase items existed: its gate decision is raised on U (`$WI raise U`), with no `gate:`
rider, and read by the state-scoped arm; a revise in it counts on in that pair, under the
older rules. **The boundary** comes when the older pair's gate is answered and acted on,
or the pair holds nothing to resume. The adopt path then runs, and the next step writes its
`<U>:<step>` pair. No cleared review, recorded answer or live dispatch is thrown away.

## Reopens

A reopen (`references/moves.md`) runs in its own record, never in U's: with a store, the
reopen item R's body (`foundation <slug>: reopen <what>`, § The work item, A reopen), which
the `dev-cycle` skill's redirect runs as its own record; store-less,
`<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md`, opened at the (d) answer, its first
line a copy of U's (d) `answer:` line, which a dispatch by the series slug runs while the
reopen is open: its record `<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md` exists, or an `NN_reopen-<what>.md` serial exists, and the series holds no `reopen <what> closed` line (row 1's store-less arm). When the serial is open and the
record is missing (another session's), the record is re-opened from the serial. Its pairs are `target: plan
<R>:<phase> <series path>` for a re-run gate and `target: full <R>:docs <worktree>` for its
landing, counted as rule 4 of that skill's foundation bullet says, and
every step in it claims, raises its gate decision on and closes R, never the original phase
item. Inside it these rows are read in order, first match wins, and rows 0–16 never are:

| # | Found | Place |
|---|---|---|
| R1 | the reopened phase's gate (G1 for Reopen requirements, G2 for Reopen architecture), or a later gate its impact list names, with no Gates passed line ending `after <its serial>`, taken in gate order, and only gates before the held gate (`references/gates.md` § 3, (d)) | that gate's re-run: pair `<R>:<phase>`; with no `NN_reopen-<what>.md` yet, its first dispatch writes it, with the operator's reopen words (the `answer N:` on the item U's `gate:` rider names; store-less, the `answer:` line in U's scratchpad record) and its impact list, which never names the held gate or any later gate; then the review on the delta, the gate decision on R, and on its approval the line `G<n> passed <date> (<ref>) after <its serial>` |
| R2 | it touched landed docs: an artifact it revised belongs to a doc set with a `landed` line (the Landing map, § Landing), and the series holds no `reopen <what> landed` line | land them: the landing step `docs`, pair `<R>:docs`, worktree `<R>-docs`, its Files in scope the touched doc sets (§ Landing); its close writes the `reopen <what> landed <YYYY-MM-DD> (<merge sha>)` line and nothing else |
| R3 | with a store, the reopen has no held gate (raised after G3), its impact list names G3, and the approved table (§ The work item, The approved table) holds a row with a new `F<n>` and no item (§ The work item, How a row's item is found), or a row's item it filed or reshaped that a hold blocks and whose grooming text does not yet hold the hold (an item left parked is exempt, as in step 3: R4's Report names it with its hold), or a row the reopen's own serial writes as `reshape <its item>` whose open item holds no reshape note for this re-run and is not awaiting a hand edit (§ Provisional features, At a G3 re-run, Awaiting a hand edit) | the G3 re-run's filing (§ The work item, After a later reopen) |
| R4 | otherwise | close (none while an item R3 reshaped is awaiting a hand edit: R's handoff is rewritten from the test to name every item still awaiting, the Report names them, and the record ends with R open, § Provisional features, Awaiting a hand edit): with a store and an impact list naming G3, the Report first names each revised row R3 did not reshape whose item is open `revised, reshape pending`, each whose item is closed (done or dropped) `reshape not run: item <id> is <status>`, each item left parked with its hold, and each removed row `removed, drop pending (item <id>)` (§ The work item, After a later reopen); then a `reopen <what> closed <YYYY-MM-DD>` line under Gates passed, then, with a store, `$WI done <R>` and `$WI handoff <U> --next "<the step it held>: back from reopen <what>"`; the reopen's record ends there |

R2 runs once, after every re-run gate: R1 matches first while any is left. A doc set the
reopen touched that is still deferred or carried has no `landed` line, so R2 leaves it to
its own landing, which lands the series as revised. Store-less, R3 never matches: the
Report lists the approved table's new rows to file, names its revised rows `revised,
reshape pending` and each row of the table before the reopen that the approved table no
longer holds `removed, drop pending`, with no item id, and R4 closes. Once R is done (store-less: its closed line written), row
1 no longer matches in U's record; the phase item's dep on R is resolved, so U's run is ready again, and the step
whose gate was answered with the reopen writes a fresh pair: a planner revision against the
reopen serial (a new serial with its `Supersedes`), its gate review, and a new gate decision
on its phase item (the `dev-cycle` skill's foundation bullet, rule 2).

## The work item

When the repo has a work-item store (the `work-items` skill), an umbrella and its phase
items carry the run:

- **The umbrella U** is the foundation item, the one the block's `Item:` names. File it at
  Frame, tag and ref only:

  ```bash
  $WI add "Foundation: <project>" -t epic --tag foundation-phase --ref <series path> --json
  ```

  or convert a resolved item (an existing request, an older series' item):

  ```bash
  $WI set <id> tags <its tags>,foundation-phase
  $WI set <id> refs <its refs>,<series path>
  ```

  The second line only when the ref is missing, so a moved series still finds it. Neither
  writes a `foundation <slug>:` line (a description, if any, is prose). U depends on the
  plan item, so `wi next` never offers it; under the `dev-cycle` skill's foundation loop
  its item body is the run's record.
- **Claim** U at Frame when standalone; an orchestrator claims it under its own rules.
- **The foundation line**: written with the first serial (`00_initial.md`), never before
  it, standalone: `$WI note <id> -- "foundation <slug>: <umbrella | lite>"`, `umbrella`
  for a full run (the item stands over its phases) and `lite` for a lite one. Under
  `dev-cycle`'s foundation loop, U's line is the Frame's last write, before any serial.
  Either way it comes after the phase items are filed and U's deps set, so a run that
  dies partway meets row 0 again. It tells § Finding the place's row 0
  that the Frame is done. Every other tagged item carries its own kind: a phase item
  `discovery`, `requirements`, `architecture` or `plan` (the redirect sends it to U), or
  `reopen <what>` (its own record).
- **The phase items**, in a full run only (lite files none: U is the one item), filed at
  the Frame's answer, standalone too, so each is there to be claimed as its phase starts, in
  this order, each under U and tagged, the discovery item only when discovery is not
  waived (waived, requirements takes no `--dep`):

  ```bash
  $WI add "Foundation discovery: <project>" -t spike --parent <U> --tag foundation-phase \
      --desc "foundation <slug>: discovery" --ref <series path> \
      --short-display-name "<project> discovery" --json
  $WI add "Foundation requirements: <project>" -t task --parent <U> --tag foundation-phase \
      --desc "foundation <slug>: requirements" --ref <series path> --dep <discovery item> \
      --short-display-name "<project> requirements" --json
  $WI add "Foundation architecture: <project>" -t task --parent <U> --tag foundation-phase \
      --desc "foundation <slug>: architecture" --ref <series path> --dep <requirements item> \
      --short-display-name "<project> architecture" --json
  $WI add "Foundation plan review: <project>" -t task --parent <U> --tag foundation-phase \
      --desc "foundation <slug>: plan" --ref <series path> --dep <architecture item> \
      --short-display-name "<project> plan review" --json
  $WI set <U> deps <its deps>,<plan item>
  ```

  Every add is idempotent by its foundation line: an open item under U with the same line
  is adopted, never added twice. Each id goes in its phase row's Item cell.
- **Claims and closes.** Each step claims its item when it opens its pair, unless it is
  already yours, and never a done item (`dev-cycle`'s foundation loop, rule 2); standalone,
  the session claims each phase item as it starts that phase. The closes are the
  `dev-cycle` skill's foundation bullet, rule 5: the discovery item at gate G0's line, the
  requirements item at the charter landing's close and the architecture item at the
  architecture landing's close (or at a deferral, § Landing), the plan item after the
  filing, U after the plan item. **Under `Driver: session`**, at gate G1's or G2's pass the
  session hands the landing over:

  ```bash
  $WI release <phase item>
  $WI handoff <phase item> --next "landing: dev-cycle on <U>"
  ```

  The released item is ready again: its dispatch redirects to U's record, whose place is the
  landing, and the landing step claims it (rule 2's claim). The session runs the `dev-cycle`
  skill on U itself, or leaves the item to whoever dispatches it. Each close under `Driver:
  session` then writes `$WI handoff <next phase item> --next "phase <kind>: the session
  drives it"`, and the session claims that item once its dep has closed: at that close when
  it ran it, at its next resume when it ran elsewhere. A claim another session holds is
  never taken: the run asks the operator first.
- **Handoff** after every gate: `$WI handoff <id>` naming the series, the gate passed and
  the next phase (`--next "phase 2: architecture"`). The item stays open until gate G3, or
  an adopt at gate G0.
- **Decisions**: each gate approval the operator owes, and each hold, is a decision raised
  with `$WI raise <id> -- '<question>'`, which gives out N and prints it, answered by an
  `answer N:` line: `<id>` is the gate's phase item for a gate decision (lite: U), and U
  for a hold. Decide later leaves a gate decision on its phase item, so `wi needs-input`
  lists it there. Before raising a gate decision, an
  unanswered one of that gate on the phase item (its headline names `gate G<n>`) is
  reused. Under `dev-cycle`, the run's own record (a reopen's: R's) gets the rider `gate:
  G<n> decision N on <phase item>`, the phase item being R in a reopen's record. With no
  store there are no phase items and no `gate:` riders: every decision is
  in the record. An older `wi` (`invalid choice: 'raise'`, exit 2): N is one more than
  the last decision number in the store, written with `$WI note <id> --raw`.
- **A reopen** is its own item, claimed at once by whoever files it:

  ```bash
  $WI add "Reopen <what>: <project>" -t task --parent <U> --tag foundation-phase \
      --desc "foundation <slug>: reopen <what>" --ref <series path> --json
  $WI note <reopen id> -- "reopened by decision N on <phase item>"
  $WI claim <reopen id>
  ```

  **Its key** is the answer that filed it, written right after the add and before the
  claim: with a store, the item recording `reopened by decision N on <phase item>` for that
  answer's N; store-less, the reopen record whose first line is that pair's (d) `answer:`
  line. Every reader of "that reopen" finds it by this key: the not-filed-again check
  here, and the `dev-cycle` skill's foundation bullet, rules 2 and 4. Before filing:
  - a reopen this answer keys already exists, open or done: it is not filed again, only
    claimed when it is open and not yet yours;
  - otherwise an open `reopen <what>` item under U with no `reopened by` line (a filing
    cut short between its add and its note) is adopted: the note is added to it, then the
    claim;
  - otherwise it is filed as above. A second reopen of the same phase, from another
    answer, is filed, its `<what>` taking the next free suffix (`requirements-2`).

  It is the root of its own record: pair refs `<R>:<step>`, worktrees and branches
  `<R>-<step>`. Store-less, R is `<slug>-reopen-<what>`, its record
  `<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md`, targeted by the series slug.
  While it is open, the current phase item depends on it (`$WI set <phase item> deps <its
  deps>,<reopen id>`) and U's run ends at row 1 (`dev-cycle`'s loop, rule 2). Its record
  runs by § Reopens, rows R1–R4; on U's return, the step whose gate was answered
  with the reopen opens a fresh pair.
- **A series moved before G3** gets its U and phase items in the new store by § Finding
  the place, A moved series, and row 0's adopt path; the old repo's open items are dropped
  there with a note naming the move.
- **The approved table** — the one definition every filing reads: the Features table as
  the series' `Supersedes` blocks compose it, through the latest serial that the G3
  decision, or its re-run after a reopen, approved. It is the item set that decision
  showed; a serial a G3 fix round wrote supersedes rows of the plan serial, and a reopen
  serial is never edited.
- **How a row's item is found** — the one rule for every reader that looks up the item
  of a Features row: step 5's check, a filing cut short, a reopen's R3 and R4, gate G3's
  duplicate exemption, and each Deps entry step 2 resolves. A row whose Action is
  `reshape <id>` has that item, `<id>`, named by its id, whatever its state (§ Provisional
  features); an id that names no item in this store gives it none, and the row is named in
  the Report, never filed. Among the items whose `parent`
  is the foundation item (`$WI ls --status all --json`), the row's item is the one whose
  `summary` ends with `§ Features, F<n>`; else, for an item filed before that suffix
  existed, the one titled with the row's Title (an older table's Feature cell); else the
  one that reading those items (`$WI show <id>`) shows was filed for it. None found: the
  row has no item. Two found, or a reading that cannot settle it: the row is named in the
  Report and not filed.
- **After gate G3 is approved** — this list is the one home for that filing, which a
  standalone run does at its Step 5 and `dev-cycle` does at its foundation bullet. In lite,
  the docs landing (§ Finding the place, row 4) runs between step 1 and step 2:
  1. Add the `G3 passed` line (ending ` after <reopen serial>` when a reopen re-ran G3) to
     the series' Foundation block (§ The Foundation block) before anything is filed (a
     file write; the series is committed only as its home's tracking mode says, the
     `investigate` skill's `references/investigation-format.md` § A repo not yet
     created). This step runs with no store too.
  2. File exactly the rows of the approved table (§ The work item, The approved table),
     in the table's order, each from its filing columns (`references/artifacts.md` § Templates, The filing columns):

     ```bash
     $WI add '<Title>' -t <Type> -p <Priority> --parent <id> --short-display-name '<Name>' \
         --dep <each entry in Deps: the item of the row it names, or the existing id> \
         --desc - --json <<'DESC'
     <Acceptance, with its ids>. test plan: <series path> § Features, F<n>
     DESC
     ```

     Title and Name are single-quoted (a `'` in a cell written `'\''`) and the description
     comes on stdin from a quoted heredoc, so a backtick or `$` in a cell is never run.
     One `--dep` per entry, a row's item found as § The work item, How a row's item is
     found, says. A row whose Action is `reshape <id>` is never added: its item is changed
     in place, in the table's order (§ Provisional features, Reshape). After the last row,
     each provisional item the reconciliation replaces or drops is closed (§ Provisional
     features, Replace and drop). Nothing is filed that the table does not hold: a change
     to the set after
     the approval is a new serial and a G3 re-run on its delta.
  3. Put each row's item that a hold blocks, filed or reshaped, to `$WI groom <feature-id>
     "<the hold>"`, so it waits for the answer, never left `todo`; an item already in
     grooming keeps its questions, `$WI groom <feature-id> "<its grooming text>; <the
     hold>"`. An item whose grooming text already holds the hold is left as it is, so a
     resume never appends it twice. An item § Provisional features left parked stays
     parked, and the Report names it with its hold.
  4. File each factored-out aspect that has no item yet: `$WI add … --parent <id>`, or
     `--ref <series path>` for an aspect that belongs to another repo.
  5. **The filing check**: each row of the approved table has exactly one item (§ The
     work item, How a row's item is found), depending on the item each entry in its Deps names. A row with none
     is filed now, by step 2's command (never a `reshape <id>` row, named in the Report
     instead), and groomed by step 3 when a hold blocks it; a
     missing dep is added with `$WI set <item> deps <its deps>,<dep>`; a row that rule
     cannot settle is named in the Report, no item dropped unasked. A
     provisional item with no reconciliation note is carried out now (§ Provisional
     features, Carried out at filing), unless it is awaiting a hand edit (§ Provisional
     features, Awaiting a hand edit), which is skipped. Nothing is filed twice.
  6. `$WI done <plan item> --note <series path>`, the plan item, when one exists; then,
     while the Landed list still holds a `landing deferred` line, `$WI handoff <id> --next
     "land the deferred docs: dispatch <slug> to dev-cycle in <future repo> once the series
     has moved"`; then `$WI done <id> --note <series path>`. None of this runs while an
     item is awaiting a hand edit: instead this step writes U's handoff (§ Provisional
     features, Awaiting a hand edit, The handoff), the Report takes its waiting form
     (SKILL.md § Step 6), and this step runs after the edit.
- **After an adopt** at gate G0: write the `G0 passed … — adopt <what>` line first
  (§ The Foundation block), close the discovery item at it, drop each open phase item
  (`$WI done <phase item> --drop --note "adopted <what> at gate G0 (<repo>#<N>)"`), then
  `$WI done <id> --drop --note "adopted <what> at gate G0 (<repo>#<N>)"`. Each provisional
  feature stays parked, gaining `$WI note <id> -- "foundation <slug> gate G0: adopted
  <what>; left parked"`. Nothing is filed; the Report names the adopted tool and the
  provisional features left parked. Setup work for the
  adopted tool is filed separately, when the operator asks for it.
- **A filing cut short.** A `G3 passed` line with the foundation item (the block's
  `Item:`, or in a moved series the item that refs the series path) not done means the
  list stopped after step 1: a resume continues it at step 2, filing only the approved
  table's rows with no item (§ The work item, How a row's item is found), carrying out
  each provisional item's outcome that has no reconciliation note yet, skipping an item
  awaiting a hand edit (§ Provisional features, Awaiting a hand edit), and filing the aspects with no item whose
  `parent:` is the foundation item yet, then steps 3–6. That finishes G3; it is not a
  re-run or a re-file.
- **A moved series past G3.** A resume that finds the `G3 passed` line in a series moved
  here (its `INDEX.md` has a `Moved from` note), when the block's `Item:` id (the field's
  first word) names no item in this repo's store (`$WI show <id>` exits 2) and no item
  here refs the series path (`$WI ls --status all --json`, which reads done and archived
  items too: an item whose `refs` holds the path as written), re-runs no gate and files
  nothing in the old repo. With a store:
  `$WI add` a new foundation item with `--tag foundation-phase --ref <series path>`, its first note
  `G3 passed <date> (<ref>) carried from <old-repo>` quoting the Gates passed line, so the
  original approval stands and no second one is asked; the note also names the old repo's
  items the series records (the block's `Item:`, any filed feature) as `<old-repo>:<id>`.
  Regenerate `INDEX.md` then, its `Item:` the new id, followed by `(was <old-repo>:<id>)`
  only when the old `Item:` was an id, and run steps 2–6 above under the new item; a
  cut-short filing resumes as above. With no store, or with `no wi found`, the Report
  lists the features to file, naming those old items the same way.
- **Factored-out aspects** are filed when factored out where the run can (standalone);
  step 4 above files any that are still unfiled, which is every one under an orchestrator.
- **After a later reopen** passes its gates, its own record lands the docs it touched
  (§ Reopens, R2) and runs the G3 re-run's filing under the foundation item (R3) from
  the approved table its G3 re-run gives (§ The work item, The approved table). Each row's
  item is found as § The
  work item, How a row's item is found, says. A row with a new `F<n>` and no item is
  filed by step 2's command and groomed by step 3 when a hold blocks it. A revised row,
  one the reopen's serials changed whose `F<n>` already has an item, is never filed again;
  one the reopen's serial writes with Action `reshape <its item>` is reshaped by R3
  (§ Provisional features, At a G3 re-run) and groomed by step 3 when a hold blocks it. At the reopen's close (R4), whether or not R3
  filed a row, the Report names every revised row R3 did not reshape whose item is open
  `revised, reshape pending`, its item staying as filed until a reshape changes it, every
  one whose item is closed (done or dropped) `reshape not run: item <id> is <status>`, and every row of the
  table before the reopen whose item is open and that the
  approved table no longer holds `removed, drop pending (item <id>)`, never dropped
  unasked. A reopen a feature's build raised is itself filed as an item under the
  foundation item when the operator takes it (`references/moves.md`). A G3 re-run takes
  step 1 alone; its filing is this bullet's.

With no store, the Foundation block's Gates passed, Held and Factored out sections are the
record, and the Report lists the features to file by hand, each with its row's filing
columns.

## Provisional features

A **provisional feature** is an item filed before the run that the run reconciles at gate
G3: an open item in the store, not one of this run's own (U, its phase items, a reopen),
whose text falls in the project's scope. With no store there are none. **Its key**, the one
text every reader finds it by, is its `parked:` reason or a Notes line:

```text
provisional: filed before foundation <slug>; reconciled at gate G3 (<plan item>)
```

(lite, with no plan item: `(<U>)`, and the dep below is on U). The block's Provisional
list names each one (§ The Foundation block); the key is the second source, so a run that
dies between a park and the first serial finds them again. Under the `dev-cycle` skill's
loop each phase's brief names them in its `Provisional features:` line (the `dev-cycle`
skill's `references/agent-brief.md` § Foundation plan variant).

**At the Frame** (SKILL.md Step 0; under the `dev-cycle` skill's loop, its foundation
bullet, rule 3), each candidate is parked or asked about:

- **Parked unasked** only in a new repo (no commit before the run's first serial, or
  created by the create-repo skill for this thread), or when the item itself names the
  project. The parked-unasked list is shown for correction: under an orchestrator in the
  Frame decision; standalone in the run's first gate decision (gate G0's, or with discovery
  waived or in a lite run, the first gate the run has).
- **Asked** otherwise, in the Frame question (standalone) or the Frame decision (under an
  orchestrator), and parked only on a yes.
- **An item someone holds** (`doing`) is parked only on the operator's yes, in a new repo
  too.
- **An item in grooming** is asked about the same way, and on a yes gains the key as a
  Notes line and is never parked: parking would clear its open questions.
- **Never re-parked.** `wi park` on a parked item overwrites its reason, so an item already
  parked keeps it and gains the key as a Notes line instead.

Each step is skipped when already done (the key present, the dep there), so a Frame that
re-runs after a death repeats nothing:

```bash
$WI park <id> 'provisional: filed before foundation <slug>; reconciled at gate G3 (<plan item>)'
$WI note <id> -- 'provisional: filed before foundation <slug>; reconciled at gate G3 (<plan item>)'
$WI set <id> deps <its deps>,<plan item>
```

the park for an open item, the note in its place for one already parked or in grooming;
`set deps` replaces the list whole, so its deps are kept and the plan item appended.

**Read as sources.** Phase 1 reads each provisional item's body: operator words in it are
quoted with the source `item <id>`, or held (gate G1).

**At gate G3** the plan serial's Provisional reconciliation table
(`references/artifacts.md` § Templates) gives each provisional item exactly one outcome,
approved with G3:

- **reshape** — the item is kept as one Features row, whose Action is `reshape <id>`;
- **replace** — the item is dropped for one or more `add` rows, Into naming their `F<n>`;
- **drop** — the item is dropped, Why saying why (a non-goal, out of scope, merged).

**Carried out at filing** (§ The work item, After gate G3 is approved, step 2). Each
outcome ends with its **reconciliation note**, `foundation <slug> gate G3: <reshape F<n> |
replace by <ids> | drop — <why>>`. An item carrying its note is reconciled, and a resume
never carries its outcome out again. **Never on an item not open here**: an id that names
no item in this store (`$WI show <id>` exits 2; in a moved series, an old repo's item,
named `<old-repo>:<id>` as § The work item, A moved series past G3, names them) is named
in the Report, `reshape | replace | drop not run: <id> is not in this store`, and nothing
runs on it; an item done or dropped is named the same way, `… not run: item <id> is
<status>`, and is never reshaped.

- **Reshape.** A row whose Action is `reshape <id>` changes its item in place, never filed
  twice, from the row's filing columns (cells single-quoted, a `'` written `'\''`; the
  description on stdin from a quoted heredoc, as step 2's command):

  ```bash
  $WI set <id> desc - <<'DESC'
  <Acceptance, with its ids>. test plan: <series path> § Features, F<n>
  DESC
  $WI unpark <id>
  $WI set <id> title '<Title>'
  $WI set <id> short_display_name '<Name>'
  $WI set <id> type <Type>
  $WI set <id> priority <Priority>
  $WI set <id> parent <U>
  $WI set <id> deps <each entry in Deps, comma-separated, each resolved as step 2's --dep>
  $WI note <id> -- "foundation <slug> gate G3: reshape F<n>"
  ```

  `$WI unpark` only while the item is parked with the key as its reason: an item parked
  for another reason stays parked, its other writes run, and the Report names it
  `reshaped, left parked: item <id> (<its parked: reason>)`; an item in grooming keeps its
  status and its questions. `set deps` replaces the list whole, so the plan item the park
  added goes; a row with no Deps clears them with `$WI set <id> deps ''`. Afterwards its
  summary ends with `§ Features, F<n>`, so § The work item, How a row's item is found,
  finds it by its suffix too. The description goes first, so a refusal leaves the item as
  it was: when `set desc` exits 3 (its old description holds a decision-record line or a
  fenced heading, the work-items plugin's `work-items` skill's `references/format.md`
  § Replacing the description), the Report names `reshape needs a hand edit (item <id>)`,
  the rest of its reshape is not run, and nothing works around it (Awaiting a hand edit,
  below, which every resume applies first); any other refusal names the row in the Report,
  not reshaped.
- **Awaiting a hand edit** — the one test every reader applies: step 2 on a resume,
  step 5, a filing cut short and step 6 (§ The work item, After gate G3 is approved), rows
  4a and 14a (§ Finding the place), R3 and R4 (§ Reopens), and the `dev-cycle` skill's
  foundation bullet, rules 2 and 5. A reshape's **key** is `<slug> F<n> reshape[ after
  <reopen serial>]`. An item is **awaiting a hand edit** while it carries an `awaiting a
  hand edit: <key>` Notes line with no later `hand edit done: <key>` line for the same
  key. An exit 3 writes the first on the item, and nothing else:

  ```bash
  $WI note <id> -- "awaiting a hand edit: <slug> F<n> reshape[ after <reopen serial>] (set desc exit 3)"
  ```

  **The handoff.** `wi handoff --next` replaces the line, so it is written in one place,
  from the test, by whichever reader meets an item awaiting: rows 4a and 14a under the
  `dev-cycle` skill's loop and step 6 on a standalone run write it on U, and R4 on R (which
  stays open). It names every item still awaiting, each with the exact first paragraph its
  row gives and its exact done line:

  ```bash
  $WI handoff <U | R> --next "awaiting a hand edit: <for each item still awaiting: <id> (F<n>), first paragraph '<Acceptance, with its ids>. test plan: <series path> § Features, F<n>', then note 'hand edit done: <slug> F<n> reshape[ after <reopen serial>]'; joined by ' | '>. For each, write that first paragraph, the record kept below it, then that note on it; then resume <slug>: the rest of each reshape runs, then the close"
  ```

  Whoever makes the edit writes the second, `$WI note <id> -- "hand edit done: <key>"`.
  Neither line begins with the reconciliation note's text. While an item is awaiting, its
  reshape is skipped: no `set desc`, no second marker, and nothing closes (step 6, rows 4a
  and 14a, R4). Once the done line is there, its reshape runs from `$WI unpark` on, and
  `set desc` never runs again for that key: the hand edit is its description.
- **Replace and drop**, after the last row is filed (a replace names the new ids), each in
  one write, so the close and its note never part:

  ```bash
  $WI done <id> --drop --note "foundation <slug> gate G3: replace by <ids>"
  $WI done <id> --drop --note "foundation <slug> gate G3: drop — <why>"
  ```

**At a G3 re-run** (§ The work item, After a later reopen): a revised row whose item is
still open may be written in the reopen's own serial with Action `reshape <its item>`, and
the G3 re-run approves it with the rest of the table. Only those rows are reshaped there:
a `reshape <id>` row of an earlier serial was carried out at its own filing and is never
run again. R3 reshapes the item by the commands above, its note `foundation <slug> gate
G3: reshape F<n> after <reopen serial>`, this re-run's reshape note; the row is reshaped,
no longer pending. An item done by then is never reshaped: the Report names it, as above.
A revised row left `add` stays `revised, reshape pending`, and a `removed, drop pending`
row stays the operator's call.

## Landing

Each approved phase lands its docs in the repo as a reviewed `dev-cycle` build: a landing
step of that skill's foundation loop (its foundation bullet, rule 2), in its own build
pair. After gate G1 the charter landing; after gate G2 the architecture landing; a lite
run's one landing after its gate; a reopen's own landing after its re-run gates
(§ Reopens, R2). Which docs each lands, and from which serials, is `references/artifacts.md`
§ Landing map. A standalone session lands by running the `dev-cycle` skill on U (store-less,
on the series slug); under `Driver: session` it hands the landing over first (§ The work
item, Claims and closes).

**Files in scope** of a landing are its own docs plus, except a reopen's, every doc set
whose Landed line reads `landing deferred` or `landing carried (older series)` when it is
dispatched:

- charter: `docs/charter.md` (or the repo's recorded name) and `CLAIM.md`;
- architecture: `docs/architecture.md`, new files under `docs/adr/`, the Status line of
  each ADR file it supersedes, and `CLAIM.md`'s interface terms;
- lite (`docs`): all of these;
- deferred docs (row 13): the deferred and carried sets alone;
- a reopen: the doc sets R2 names.

The `dev-cycle` skill's Step 5.2 rejects any other file. A landing writes one Landed line
for each doc set it landed, so each `deferred` or `carried` line is answered by its own
`landed` line.

**`CLAIM.md`** lands the draft gate G1 (or a reopen's G1 re-run) approved, with the
interface terms gate G2 (or its re-run) approved, through the `ownership:claim-md` skill's
write mode when the session lists it, else as the file the series approved, and with no
further decision. Its Status line names the later of those approvals, and an Amendments line
names each, by its date and its decision ref `<repo>#<N>` on its phase item (with no store,
the date alone). An upkeep change lands with its `(upkeep, reported)` Amendments line.

**A repo not yet created.** The series lives in its owning repo when its Confirmed
Assumptions name no future repo (the `investigate` skill's
`references/investigation-format.md` § A repo not yet created) or its `INDEX.md` carries a
`Moved from` note. While it does not, a landing step lands nothing. It first closes its
phase item with the deferral as the note, `$WI done <phase item> --note "<charter |
architecture> landing deferred (<future repo> not created)"` (lite, store-less and the
deferred docs step: nothing to close, rule 5), then writes that line in the Landed list, and the
loop goes on: the close comes first, so a line in the list always has its item closed. The
first landing in the owning repo carries every deferred set; when no later landing is due,
row 13 lands them on the loop's next run after the series has moved to the owning repo, and
a lite run's deferred docs land by row 4 the same way. No landing ever writes into the
series' interim repo.

Where the docs live is asked once per repo, at the first run's Frame, and recorded in
Confirmed Assumptions; the recommendation is tracked `docs/` and `docs/adr/`, the charter at
`docs/charter.md`. A repo whose earlier run landed `docs/requirements.md` keeps that name. In
a public repo the docs carry no estate detail (no host names, private paths or other repos'
internals); the series keeps those.

## Older series

A series written before a part of this shape existed keeps what it has and upgrades at its
next phase boundary, never mid-phase. It never re-runs a passed gate.

- **Discovery.** A full series whose phase table has no `discovery` row began before
  discovery. Until its offer is answered, it reads discovery as
  `skipped (run began before discovery)` (§ Finding the place, row 7). One with no
  `G1 passed` line is offered discovery in its next gate decision, default skip: a no
  writes the `discovery` row as `skipped (run began before discovery)`; a yes runs the
  discovery phase, writing `NN_discovery.md` at the next free number (never a second
  `00_initial.md`, which already holds the frame and the requirements), its Serial cell
  naming it, and the gate it was offered at re-runs on the delta after gate G0. One
  past G1 writes the row `skipped (run began before discovery)` at its next regeneration,
  with no offer. Its requirements serial stays `00_initial.md`; the table's Serial cell
  says so.
- **The foundation line.** A series with a Foundation block whose U carries no
  `foundation <slug>:` line began before the line existed. Row 0 sends it to the Frame's
  adopt path at its next phase boundary, and that path writes the line last.
- **No `Item` column.** A series written before phase items existed: its old item becomes
  U (the conversion in § The work item, tag and ref only), and the adopt path files phase
  items for the phases still to run. A run past G3 is left as it is.
- **Landings.** A series that passed gate G1 or G2 before landings existed has no `landed`
  line for that gate's docs. With a store, row 0's adopt path writes `<charter |
  architecture> landing carried (older series)` for each, and the next landing step carries
  it (rows 10 and 12), or row 13 when none is due; store-less, rows 10 and 12 land them
  directly. A series whose plan holds an `F0` (land the view) feature finished its plan
  before landings: it reads every landing resolved, and its `F0`, filed or still to file,
  lands the docs as it was planned.
- **Filing columns.** A plan serial whose Features table has no filing columns
  (`references/artifacts.md` § Templates, The filing columns), not yet past G3, gains them
  in its next revision: gate G3's checklist asks for them. One past G3 is left as it is:
  its items are found as § The work item, How a row's item is found, says (its items
  filed before the suffix, by title or by reading). A row it files late, after a cut short
  filing or a reopen, goes through step 2's command: from its filing columns when it has
  them (a row a reopen's serial added), else with Title its Feature cell (a short title of
  at most 120 characters when the cell is longer), Name that title's first 40 characters,
  Type `feature` and Priority 2. Either way its summary carries the `§ Features, F<n>`
  suffix.
- **Provisional features.** A run not past G3 that upgrades parks or records its
  provisional features on the adopt path, as the Frame would (§ Provisional features, At
  the Frame); one past G3 is left as it is.
- **Runs begun before landings, with phase items.** A requirements item an earlier run
  closed at G1, with no Landed line for the charter, reads row 10 as due: the charter
  landing runs and writes its line, its done item neither claimed nor closed again (the
  `dev-cycle` skill's foundation bullet, rules 2 and 5). A pair mid-phase is kept until it
  is resolved (rule 2's keep), so a run caught mid-architecture, a revise answer pending
  included, acts on that pair first and lands the charter only after its gate is answered
  and acted on, never writing a pair over it.

**Adoption.** The adopt path (§ Finding the place) adopts what a store already holds:

- **Edges, statuses and claims are kept.** Adoption adds U (filed, since no item is the
  run's target there, or the item the operator names, converted), and to each adopted item
  its foundation line as a Notes line, then the tag (`$WI note <id> -- "foundation <slug>:
  <kind>"`, then `$WI set <id> tags <its tags>,foundation-phase`: the line before the tag,
  so a tagged item never lacks its line), the ref and the parent. It never replaces an
  item's tags, only appends one.
- **A prior-art spike not yet done** becomes the discovery item. **One already done** is
  evidence for a new discovery item filed with a dep on it, and the requirements item, when
  still `todo`, gains that dep (`$WI set <requirements item> deps <its deps>,<discovery
  item>`, the one re-chain). A requirements item already in progress under another session
  keeps its claim and its deps; G1's checklist requires the `G0 passed` line, so
  requirements cannot pass before G0.
- **G0 from the record.** When the store records the operator's build answer on an item
  there with a ref (an `answer N:` line), adoption writes `G0 passed <date> (<repo>#<N>) —
  build` from it: the done prior-art spike is mapped as the discovery item, no new
  discovery item is filed, and no gate decision is raised: the operator's recorded answer
  is the approval, and the line names it. Otherwise
  adoption files the new discovery item and raises G0 once, to confirm the answer, citing
  where it was reported.
- **A reopen in flight** — a `re-run after <reopen serial>` row with no line ending
  `after <that serial>`, and no reopen item for it: adoption files R for that serial
  (§ The work item, A reopen, its key line `reopened by <reopen serial> (adopted)`, since
  no answer filed it; store-less, it opens R's record from the serial), so row
  1's open-reopen arms find it and its record runs by § Reopens.
- A decisions item stays what it is. Parked features already depending on the plan item
  are recorded as provisional, never re-parked (§ Provisional features, At the Frame).
