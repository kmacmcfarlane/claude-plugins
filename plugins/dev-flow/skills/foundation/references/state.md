# State across sessions

Loaded from `foundation` at Frame (to resume) and whenever a serial, the index, the item or
the living docs are written. The skill keeps no state of its own: no hooks, no settings, no
directory outside the series, the work item and the repo's own docs.

| Layer | Holds | Read by |
|---|---|---|
| **The series** | one serial per phase pass, append-only; `INDEX.md` regenerated with a Foundation block, which records each gate's passing | a resumed session, which reads the whole series as the format requires; `dev-cycle` and `implement` for the plan serial |
| **The work items** (when a store exists) | the umbrella U, the foundation item: its handoff (`doing`, `next`), the run's record under `dev-cycle`, and the holds as `decision N:` / `answer N:` lines; a visible phase item per phase under it, chained by deps, each holding its gate's decision (a second source for gate status: they stay behind when the series moves to another repo); factored-out aspects and the plan's features as items with `--parent` U and real deps (§ The work item) | `wi prime`, `wi needs-input`, the `work-review` skill |
| **The repo's living docs** | the current view, regenerated from the series by feature `F0` | every later session; humans |

The serials keep how understanding changed; the regenerated docs show the current rationale
as if it had been reached in order. The docs are written only by `F0`, built after gate G3
and re-filed after each later reopen (§ Living docs), so during a run, and while a reopen
is in flight, they lag the series: when the two disagree, the series wins.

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
the guard. No phase-1 or phase-2 serial carries a placeholder section.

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

### Held
| # | Question | Needed by | Owner |
|---|---|---|---|

### Factored out
| Aspect | Went to | Seam kept |
|---|---|---|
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
  none to follow, as for a reopen's last re-run gate — its only writes in the series, with a
  carried gate's Gate cell; the planner fills the gate's row. A gate a reopen re-ran gets its line ending
  ` after <reopen serial>`. For G3 that is step 1 of § The work item, After gate G3 is
  approved.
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
- **Item**: the foundation item's id, or `none`. A reader takes the id from `Item:`'s first
  word; `(was …)` is a note, written when a moved series files under a new item here
  (§ The work item, A moved series past G3).
- **Moved from**: the note a moved series' `INDEX.md` carries under its provenance line
  (the `investigate` skill's `references/investigation-format.md`) is carried forward on
  every regeneration.
- Under an orchestrator the planner writes all of the block but the Gates passed lines
  (and a carried gate's Gate cell), the Item cells from the ids its brief names.
  From the second phase on, the brief carries the previous gate's verdict, its `CLEAR`
  round, and whether it was approved (with the answer, its date and its decision ref) or
  reported; the planner fills that gate's Gate, Operator and Approved cells from it, and
  carries the Gates passed list forward whole.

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
the step it names is the ref of that step's pair, `<U>:<step>`. The rows are read in order
and the first match wins:

| # | Found | Place |
|---|---|---|
| 0 | the Frame not done: with a store, the foundation item carries no `foundation <slug>:` line, and the series' block holds no `G3 passed` line and no G0 line ending `— adopt` (a finished older series is left as it is); store-less, the series has no Foundation block and the run holds no Frame answer | the Frame; with a store it takes its **adopt path** when the series already has a Foundation block (an older series) or the store already holds this run's phase-shaped items (§ Older series, Adoption) |
| 1 | an open reopen of this series: with a store, an item tagged `foundation-phase` whose foundation line is `reopen <what>`, not done; store-less, a reopen is open while its record `<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md` exists, or an `NN_reopen-<what>.md` serial exists, and the series holds no `reopen <what> closed` line; or a phase-table row whose Gate reads `re-run after <reopen serial>`, with no Gates passed line ending `after <that serial>`, the held gate's row and later ones ignored (`references/gates.md` § 3, (d)) | that re-run, in the reopen's own record (§ Reopens): under `dev-cycle` U's loop ends here (its foundation bullet, rule 2), and standalone the session runs the reopen next |
| 2 | a `G0 passed` line, or a lite `G3 passed` line, ending `— adopt <what>` | finished (adopted): nothing runs; the Report names the adopted tool |
| 3 | lite, no `G3 passed` line | the `all` phase (discovery first when the Frame took it) |
| 5 | lite, `G3 passed`, the foundation item not done | the filing, at its first step not done (§ The work item, A filing cut short) |
| 6 | lite, the foundation item done | finished |
| 7 | full, an older series (its phase table has no `discovery` row) whose discovery offer is not answered | read discovery as `skipped (run began before discovery)` (§ Older series); go on |
| 8 | full, no `G0 passed` line, discovery not skipped | discovery |
| 9 | full, no `G1 passed` line | requirements |
| 11 | full, no `G2 passed` line | architecture |
| 14 | full, no `G3 passed` line | plan |
| 15 | full, `G3 passed`, the foundation item not done | the filing, at its first step not done (§ The work item, A filing cut short) |
| 16 | full, the foundation item done | finished |

Rows keep their numbers; the gaps are left for landing rows beside their gates. Whether a
gate's line counts is § The Foundation block's What marks a gate passed (a done foundation
item, or its approval's `answer N:` line, is a second source). With no store there is no
foundation item: rows 5 and 15 never match, and after a `G3 passed` line the run is
finished, its Report listing the features to file (rows 6 and 16).

**The adopt path** is the Frame's "file or adopt" taken on the adopt side, in this order:

1. **Raise only what is unrecorded.** With a Foundation block, no Frame decision is raised
   for what the block already records: the size (from its phase table), the docs home (its
   Confirmed Assumptions) and discovery (row 7's offer stands). With no block, the Frame
   decision is raised as usual, unless the record already holds the Frame's answer, and
   lists the items it will adopt.
2. **Adopt or file the phase items** for the phases still to run (§ Older series,
   Adoption). Adopted items keep their edges, statuses and claims, and get the foundation
   line before the tag. Items are filed idempotently, keyed on the foundation line.
3. **Set U's deps**: `$WI set U deps <its deps>,<plan item>`.
4. **Write U's line last**, so a run that dies partway meets row 0 again and repeats the
   path without asking again.

**Only at a phase boundary.** The adopt path waits while U's record's current pair is an
older run's pair (its ref is not `<U>:<step>`) and that pair is **mid-phase**. Mid-phase
means any of:

- PHASE `DISPATCH` or `RETURN` (the `dev-cycle` skill's `references/resume.md` § The
  reduction);
- a verdict that is not `CLEAR`;
- a `CLEAR` whose gate decision is not yet raised;
- a gate decision not yet answered;
- an answer not yet acted on: a revise or reopen answer whose dispatch or filing has not
  happened, or an approval whose `G<n> passed` line is not yet written.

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
<R>:<phase> <series path>`, counted as rule 4 of that skill's foundation bullet says, and
every step in it claims, raises its gate decision on and closes R, never the original phase
item. Inside it these rows are read in order, first match wins, and rows 0–16 never are:

| # | Found | Place |
|---|---|---|
| R1 | the reopened phase's gate (G1 for Reopen requirements, G2 for Reopen architecture), or a later gate its impact list names, with no Gates passed line ending `after <its serial>`, taken in gate order, and only gates before the held gate (`references/gates.md` § 3, (d)) | that gate's re-run: pair `<R>:<phase>`; with no `NN_reopen-<what>.md` yet, its first dispatch writes it, with the operator's reopen words (the `answer N:` on the item U's `gate:` rider names; store-less, the `answer:` line in U's scratchpad record) and its impact list, which never names the held gate or any later gate; then the review on the delta, the gate decision on R, and on its approval the line `G<n> passed <date> (<ref>) after <its serial>` |
| R3 | with a store, the reopen has no held gate (raised after G3), its impact list names G3, and the revised features are not all filed | the G3 re-run's filing (§ The work item, After a later reopen) |
| R4 | otherwise | close: a `reopen <what> closed <YYYY-MM-DD>` line under Gates passed, then, with a store, `$WI done <R>` and `$WI handoff <U> --next "<the step it held>: back from reopen <what>"`; the reopen's record ends there |

R2, the reopen's landing of the docs it touched, comes with the landings; rows keep their
numbers. Store-less, R3 never matches: the Report lists the revised features to file, and
R4 closes. Once R is done (store-less: its closed line written), row 1 no longer matches in
U's record; the phase item's dep on R is resolved, so U's run is ready again, and the step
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
  the session claims each phase item as it starts that phase. A phase item closes when its
  gate passes, right after the gate's line: `$WI done <phase item> --note <series path>`
  (discovery at G0, requirements at G1, architecture at G2); the plan item after the
  filing, U after the plan item. Under `Driver: session` the close then writes `$WI
  handoff <next phase item> --next "phase <kind>: the session drives it"`, and the session
  claims that item once its dep has closed: at that close when it ran it, at its next
  resume when it ran elsewhere. A claim another session holds is never taken: the run asks
  the operator first.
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
  runs by § Reopens, rows R1, R3 and R4; on U's return, the step whose gate was answered
  with the reopen opens a fresh pair.
- **A series moved before G3** re-files its open phase items under its U in the new store,
  as the Frame files them, and drops the old ones with a note naming the move.
- **After gate G3 is approved** — this list is the one home for that filing, which a
  standalone run does at its Step 5 and `dev-cycle` does at its foundation bullet:
  1. Add the `G3 passed` line (ending ` after <reopen serial>` when a reopen re-ran G3) to
     the series' Foundation block (§ The Foundation block) before anything is filed (a
     file write; the series is committed only as its home's tracking mode says, the
     `investigate` skill's `references/investigation-format.md` § A repo not yet
     created). This step runs with no store too.
  2. File each feature of the plan serial's Features table as an item, in the table's
     order: `$WI add … --parent <id>`, with a `--dep` naming the filed item of each
     feature it depends on.
  3. Put each filed feature that a hold blocks to `$WI groom <feature-id> "<the hold>"`,
     so it waits for the answer.
  4. File each factored-out aspect that has no item yet: `$WI add … --parent <id>`, or
     `--ref <series path>` for an aspect that belongs to another repo.
  5. `$WI done <plan item> --note <series path>`, the plan item, when one exists, then `$WI done <id> --note
     <series path>`.
- **After an adopt** at gate G0: write the `G0 passed … — adopt <what>` line first
  (§ The Foundation block), close the discovery item at it, drop each open phase item
  (`$WI done <phase item> --drop --note "adopted <what> at gate G0 (<repo>#<N>)"`), then
  `$WI done <id> --drop --note "adopted <what> at gate G0 (<repo>#<N>)"`. Nothing is filed; the Report names the adopted tool. Setup work for the
  adopted tool is filed separately, when the operator asks for it.
- **A filing cut short.** A `G3 passed` line with the foundation item (the block's
  `Item:`, or in a moved series the item that refs the series path) not done means the
  list stopped after step 1: a resume continues it at step 2, filing only the features and
  aspects with no item whose `parent:` is the foundation item yet, then step 5. That
  finishes G3; it is not a re-run or a re-file.
- **A moved series past G3.** A resume that finds the `G3 passed` line in a series moved
  here (its `INDEX.md` has a `Moved from` note), when the block's `Item:` id (the field's
  first word) names no item in this repo's store (`$WI show <id>` exits 2) and no item
  here refs the series path (`$WI ls --status all --json`, which reads done and archived
  items too: an item whose `refs` holds the path as written), re-runs no gate and files
  nothing in the old repo. With a store:
  `$WI add` a new foundation item with `--ref <series path>`, its first note
  `G3 passed <date> (<ref>) carried from <old-repo>` quoting the Gates passed line, so the
  original approval stands and no second one is asked; the note also names the old repo's
  items the series records (the block's `Item:`, any filed feature) as `<old-repo>:<id>`.
  Regenerate `INDEX.md` then, its `Item:` the new id, followed by `(was <old-repo>:<id>)`
  only when the old `Item:` was an id, and run steps 2–5 above under the new item; a
  cut-short filing resumes as above. With no store, or with `no wi found`, the Report
  lists the features to file, naming those old items the same way.
- **Factored-out aspects** are filed when factored out where the run can (standalone);
  step 4 above files any that are still unfiled, which is every one under an orchestrator.
- **After a later reopen** passes its gates, the orchestrator (`dev-cycle`), or the
  standalone session, files `F0`'s re-run as a new item under the foundation item, beside
  the revised features the impact list names. A reopen a feature's build raised is itself
  filed as an item under the foundation item when the operator takes it
  (`references/moves.md`). A G3 re-run takes step 1 alone; its filing is this bullet's
  (`F0`'s re-run and the revised features the impact list names).

With no store, the Foundation block's Gates passed, Held and Factored out sections are the
record, and the Report lists the features to file by hand.

## Living docs

Feature `F0` regenerates the current view from the series: `docs/requirements.md` (the
phase-1 artifacts), `docs/architecture.md` (the phase-2 artifacts), `docs/adr/NNNN-<title>.md`
(one per ADR, append-only: a superseded ADR keeps its file and gains its Status line), and
the repo's `CLAIM.md`, through the `ownership:claim-md` skill's write mode when the
session lists it, landing the draft that gate G1 (or a reopen's G1 re-run) approved, with
the interface terms gate G2 (or its re-run) approved, and no further decision: the Status
line names the later of those approvals, and an Amendments line names each, by its date and
its `decision N:` line on the foundation item (with no store, the date alone); else as the
file the series approved. After every reopen that passes its gates, `F0`'s re-run is filed
as a new item under the foundation item (§ The work item) and built like any feature.

Where the docs live is asked once per repo, at the first run's Frame, and recorded in
Confirmed Assumptions; the recommendation is tracked `docs/` and `docs/adr/`. In a public
repo the docs carry no estate detail (no host names, private paths or other repos' internals);
the series keeps those.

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
  are recorded as provisional, never re-parked.
