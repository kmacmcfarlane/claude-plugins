# claude-plugins

**Tools for humans and agents to address common problems with using an LLM harness to
develop code.**

This repository is a Claude Code plugin marketplace. The marketplace itself is the kit —
there is no single kitchen-sink plugin. Each plugin is named for an *aim*: the answer to a
problem a user would state out loud ("I keep losing context", "I want unattended runs", "I
want a plan before I code"). Install the ones that match your problems; leave the rest.

## Families

Three product families, named provisionally pending review:

| Family | What it is | Where it lives |
|---|---|---|
| **Harness capabilities** | Plugins that shape the development loop itself; may register hooks, a status line, or settings | This marketplace (`kmacmcfarlane/claude-plugins`) |
| **Expertise packs** | Content — knowledge, procedures and helper scripts for a domain or tool; make Claude good at stack X. Never hooks or settings | A second marketplace, `kmac-expertise` (repo `claude-expertise`) — **live at [github.com/kmacmcfarlane/claude-expertise](https://github.com/kmacmcfarlane/claude-expertise)** |
| **Webui chat skills** | Skills for LLM chat sessions in web UIs, not for a coding harness | The `chat` plugin — **family home under review** |

The cleanest way to say the split: **harness plugins** shape the loop and may alter harness
behavior; **content plugins** carry knowledge, procedures and helper scripts, never hooks
or settings. The harness-behavior quarantine
(principle 3) then holds structurally, because a content marketplace simply never ships
hooks.

## The doctrine

These seven principles are the ruler every plugin in this marketplace is measured against.
**This section is the canonical statement** — do not restate the principles elsewhere in the
repo; link here.

1. **One plugin, one aim.** The description completes "install this if you want ___" in one
   clause. If it needs an "and", it is two plugins.
2. **Standalone test.** Every plugin is independently installable and useful with nothing
   else from the marketplace present — except the hard dependencies it declares in
   `plugin.json` (principle 4), which count as part of the install because the framework
   brings them. The test is applied to the plugin plus its declared hard dependencies.
   Whatever fails that test lives *inside* the plugin whose aim it serves.
3. **Harness-behavior quarantine.** Hooks, status lines, and settings writes belong only in a
   plugin whose stated aim *is* that behavior. Knowledge skills never carry hooks as
   passengers.
4. **Dependencies: soft by default, declared, directional — hard only when it cannot be
   otherwise.** A soft dependency **degrades, discloses, and hints once** when the other side
   is absent. *Degrade:* the plugin keeps doing its job without the peer. *Disclose:* when
   that changes what the user gets, the run's result says what was skipped, in one plain
   clause; a run whose result is unchanged says nothing. *Hint once:* the first time the loss
   happens in an attended, top-level session, the plugin names the peer, what it adds and its
   install command, in one line: once per install from a hook, at most once per session from
   a skill. Never at install, never because a peer is merely absent, never a question or a
   dialog, never mid-flow, and never when the user has switched hints off. The mechanics are
   in [CLAUDE.md](CLAUDE.md) § Conventions. A dependency is declared in the plugin
   description, by name only, and in the catalog, whose cell says what it adds and how the
   plugin degrades without it; it points at a named support plugin or an external repo.
   The one exception is a **hard** dependency, which the framework installs with the
   dependent and without which it disables the dependent. A plugin may declare one only when
   it has no function at all without the other, the edge stays within this marketplace, the
   declaration is in its `plugin.json` `dependencies` (never its `marketplace.json` entry,
   which the framework also reads), and the catalog marks it (hard). A plugin that merely
   reads another's data is never hard: it keeps a fallback, because a hard edge would switch
   it off whenever the support plugin is off. Never undocumented peer prose-coupling.
5. **Names are API.** Names end up in plugin data dirs, absolute paths inside `settings.json`,
   hook state dirs, and muscle memory. Choose for decades. See *Naming practices* below.
6. **New aim → new plugin.** Never stretch an existing description to cover something new.
   Small is fine; incoherent is not.
7. **The catalog is the front door.** This README carries the problem-indexed catalog
   (aim → plugin → depends-on) and the contributor decision tree, and every change to the
   shape of the marketplace updates it in the same commit.

## Catalog

Problem-indexed. **Status is load-bearing:** *current* rows exist on disk today and are
installable from this marketplace; *moved* rows live in the expertise marketplace, not here.
Names are **provisional** pending operator review.

**Depends on** uses one notation (principle 4). **(hard)** — declared in the dependent's
`plugin.json` `dependencies` (never its `marketplace.json` entry): installing the dependent
installs it, and the dependent is disabled without it. **(soft; …)** — not declared; the
dependent degrades when it is absent, and the note says what it gains when present.
**(external)** — a tool or repo outside this marketplace, named in the plugin description,
never declared. Every (hard) in this column is declared in `plugin.json`, and every declared
dependency is marked (hard) here.

| Aim — "install this if you want…" | Plugin | Status | Depends on |
|---|---|---|---|
| …project context for the `ai-scripts` Python CLI utilities | `ai-scripts` | **moved** to the expertise marketplace (live at [github.com/kmacmcfarlane/claude-expertise](https://github.com/kmacmcfarlane/claude-expertise)) | — |
| …structured product research in a web chat session | `chat` | current; *family home under review* | — |
| …to survive the finite context window (gate, checkpoint, rehydration, token-spend report) | `context-guard` | **current** | `statusline-hub` (soft; exact depth from the sensor record it writes, when it owns the status-line slot or tees from another renderer, and the weekly reading `usage-report`'s item mode shows a share of the week from; installing `statusline` brings it), `work-items` (soft; the checkpoint fills `items:` and writes open-item residue with `wi`, from the installed plugin's copy, never the working checkout's (nor a sibling repo's it routes to), when a store exists; with none, both are skipped; with a store and no `wi`, the residue stays in the manifest and its `Next` says the items were not updated; rehydration names `wi prime` only when a store exists), `dev-flow` (soft; `usage-report`'s item mode sums the spend of the agent ids `dev-cycle` records on a work item (its `agent:` lines, split by its `target:` lines; an older record's `budget:` lines too); without it an item carries none, and the item mode has no spend to report), `research` (soft; `usage-report`'s item mode sums the spend of the agent ids its research skills, `chain-of-verification` and `deep-investigation`'s lanes record on a work item (their `agent:` lines, bucketed as research); without it an item carries none of those) |
| …an always-on status line (context left — the session's and each sub-agent's, in the agent panel — plan usage, model, session name) | `statusline` | **current** | `statusline-hub` (hard; the hub owns the status-line slot, and the footer draws as one of its display hooks), `context-guard` (soft; epoch and checkpoint thresholds in the gauge when installed) |
| …to share the status-line slot, so the data Claude Code hands the status line reaches the tools that read it whatever renders the line (the hub owns the slot and runs the hooks other plugins register, or its `tee` feeds the record from another renderer) | `statusline-hub` | **current** | `statusline` (soft; its footer is the hub's first display hook, and the hub takes over a slot an earlier `statusline` version installed once that footer has registered), `context-guard` (soft; a `statusLine` entry still naming the status-line copy `context-guard` once shipped, in its data dir, counts as an older footer entry: the hub takes its slot once that copy draws nothing, and while it still draws says once that installing `statusline` lets the hub take over) |
| …a plan before you code: investigate → reviewed plan → verified implementation, a foundation session for a new project (discovery, requirements, architecture and a phased plan behind review gates), and a standing librarian that takes custody of a repo's work (files, dispatches, reviews, lands) | `dev-flow` | **current** | `work-items` (soft; `librarian-mode`, `dev-cycle`, `investigate`, `implement`, `foundation` and `deep-investigation` find `wi` by the same lookup, from the installed plugin's copy, never the working checkout's; `investigate` and `implement` show, claim and close an item with it, and without it say the item was not updated; `librarian-mode` stops at start without it, naming the install command; `dev-cycle` runs without it on a scratchpad record; `foundation` keeps its run on an umbrella item with a visible phase item per phase, each holding its gate's decision, and its holds and filed features under it, parks features filed before it as provisional and reconciles them at the plan gate (reshaped in place, replaced or dropped), and without a store, or without `wi`, keeps them in the series and lists the features to file; `deep-investigation` runs record their dispatches on a work item, and without a store in their strategy doc), `statusline-hub` (soft; when a `model: fable` pin cannot run, `librarian-mode` and `dev-cycle` name the rate-limit reset time in the question to the operator, `librarian-mode`'s quota sense reads its five-hour and weekly usage, `dev-cycle`'s guard on the finish round past the fourth review reads the same weekly usage through the quota sense (without a reading that round is asked), from the sensor record it writes; without it the quota sense has a reading only from a live `claude-analytics` sink, and otherwise reports no signal; installing `statusline` brings it), `claude-analytics` (external, soft; the quota sense reads its sampler's sink, `${CLAUDE_CONFIG_DIR}/claude-analytics/samples/`, as usage history when it is live, and samples the sensor record itself into `${CLAUDE_CONFIG_DIR}/claude-kit/librarian/` without it), `context-guard` (soft; `investigate` offers a checkpoint-then-implement path when its checkpoint skill is present; `librarian-mode` answers its gate advisories with a checkpoint and weighs its manifest and ledger when it rehydrates, and without it says so in each conversation's first summary (no checkpoint, no context gate) and keeps the store's handoffs current at each idle turn and landing), `kit-dev` (soft; the `investigate` and `implement` retrospectives hand findings to its user-invoked `update-kit`; without it the findings stand as the record; `dev-cycle`'s briefs point a skill change's builder and reviewer at its `create-skill`, from the installed plugin, never the tree under review, and without it say the authoring rules are the brief's, the repo's and the review checklist's own), `create-repo` (soft; `investigate`'s scoping gate and `foundation`'s Frame point the user at it when the target repo does not exist yet), `sandbox` (soft; `investigate` and `deep-investigation` point to its skill for container mounts, `investigate`'s series move follows its sidecar commit rule, and `investigate` and `implement` point to its worktree-mode section for worktree details; without it the steps stand as written), `operator-interaction` (soft; `librarian-mode` and `dev-cycle` put their decision-channel decisions to the operator per its `decisions` skill, `deep-investigation` puts its closed choices per its `decisions` skill through the research skill's ask section, `foundation` puts its questions and gate decisions per its `decisions` skill, and `librarian-mode` and `dev-cycle` name items in their Reports per its `plain-names` skill, `librarian-mode` records the shown and seen times its `decision-page` skill hands over, and `librarian-mode` writes each card record to its `decisions` skill's card-record reference and runs its `decision-page` skill's checker on each record before storing it, when node is present, when it is installed (without the checker the record is stored after `wi`'s own checks and the Report says so); without it, the librarian's numbered `decisions needed:` list, dev-cycle's own channel and `deep-investigation`'s plain lettered ask stand, and their templates' `<plain name> (<tag>)` stands as the naming rule), `ownership` (soft; `foundation` writes or proposes its phase-1 scope through its `claim-md` skill when the session lists it, and its architecture gate checks the contracts against the claim's `## Boundaries` and `## Interfaces`; without it, the claim is read and proposed in the series as a file, unchecked, and the result says so), `research` (soft; `deep-investigation` runs its lanes on its `research-lane` agent, verifies on its `research-verifier`, and applies its scan floor, sheet check and held-path rules, found by `deep-investigation`'s own lookup of the installed plugin; without it `deep-investigation` writes its strategy doc and stops before the first lane, says why with the install line, and resumes from the strategy doc once it is installed; `foundation` runs its discovery spikes (prior art first) and any fact a phase rests on through its `research` skill, and without it looks them up in-session, says research was not run and hints once; `dev-cycle`'s routing and resume name its routing and record lines) |
| …research into sourced, verified findings and fact-checked answers: a stated intensity and cost, lanes on a cheaper model, a verifier that is not the author, one synthesis, landed as a reply, a report, a run record or a curated knowledge base, with a RESEARCH.md at the repo root that tells any agent where its research lands and its shape | `research` | **current** | `work-items` (soft; the research skills and `chain-of-verification` find `wi` by the same lookup, from the installed plugin's copy, never the working checkout's, and record their dispatches on a work item they file or are named; without a store, or without `wi`, the lines go in the run's brief or report), `statusline-hub` (soft; the research skills read its five-hour and weekly usage from the sensor record it writes to size a run; without it they ask; installing `statusline` brings it), `operator-interaction` (soft; the research skills put their intensity, round and other asks per its `decisions` skill, as text, never a dialog; without it each ask is a plain lettered list), `context-guard` (soft; the research skills checkpoint before synthesis when its checkpoint skill is in the session), `dev-flow` (soft; `chain-of-verification`'s checks run on its `scout` agent, and on `general-purpose` without it; the deep lane steps down below the quota reserve read from its `librarian-mode` quota sense, found by the research skill's own lookup, and without it reads as not below; destination rule 4 lands a run in an `investigate` series, keyed on the series directory on disk, so it holds without the plugin) |
| …repo-durable work items and a pluggable work source | `work-items` | **current** | `statusline-hub` (soft; `work-review` adds a quota line and weighs its advice by the five-hour and weekly usage in the sensor record it writes; without it the review says it has no quota reading), `operator-interaction` (soft; a decision `work-review` puts to the operator follows its `decisions` skill, and its overview names items per its `plain-names` skill, when loaded, and a stored decision's `card:` line names its `decisions` skill's card-record reference; without it, a numbered list, and the review's own plain-words rule, and `wi` writes and reads card records all the same, only the reference the line points to is absent) |
| …isolated execution for agent sessions (containers, and the checkout/worktree convention) | `sandbox` | **current** | claude-sandbox repo (external) |
| …unattended agent loops over a backlog ("ralph") | `ralph` | **current** | claude-sandbox repo (external, required; its `init-ralph` seeds `backlog.py`, and the loops run in its containers), `sandbox` (soft; its skill bootstraps and troubleshoots those containers), `work-items` (soft; the `wi` ↔ `backlog.yaml` bridge, `wi export/import --format backlog-yaml`, two explicit `wi` commands run on demand, with `wi` from the installed plugin's copy, never the working checkout's; without it neither runs, and `backlog-yaml` says so) |
| …to start a new repo for a thread of work, with an agent session launched on it | `create-repo` | **current** | claude-sandbox repo (external, soft; `init` bootstraps the repo's `.claude-sandbox/` and the launch command runs the session in its container; without it the repo is created all the same and the command is plain `claude`), `kit-dev` (soft; `new-project-from-template` scaffolds a claude-templates template as the goal), `sandbox` (soft; its skill troubleshoots an `init` or launch that fails), `dev-flow` (soft; the launched session runs a thread that needs requirements and architecture before code with its `foundation` skill, and the first investigation with its `investigate` skill, when installed, and investigates directly and says so without them), `operator-interaction` (soft; a critical doubt over a `.gitignore` line is put to the operator per its `decisions` skill when loaded; without it, a plain question) |
| …your agents to put what they need from you in a form you can act on where it appears | `operator-interaction` | **current** | claude.ai Artifacts (external, soft; `decision-page` publishes its answer page there with the `db` capability, and a docs connector serves its tick-box fallback; without either it puts the decisions in chat), node (external, soft; `decision-page`'s pre-publish check; without it the check is by reading) |
| …each repo to declare its ownership claim — what it owns, what next to it is not ours and whose it is — so ownership questions stop recurring | `ownership` | **current** | `work-items` (soft; `wi` files a claim change with its decision and the fix items a check finds; without it the change is put in chat with its text, the findings are listed, and the result says what was not filed), `kit-dev` (soft; `write` points a split not yet made at its `factor-analysis`; without it the splitting rule is applied in the session; either way the split is proposed to the operator, and agreed, before any claim is drafted), `dev-flow` (soft; the check compares a repo's `## Librarian` `Not owned:` lines with `## Not ours` by name when the repo has both, and its `Systems:` lines across repos for overlaps, contradictions and gaps, and in a librarian session a claim change runs through its librarian cycle; the check keys on the lines in the file, so without the plugin nothing is lost), `operator-interaction` (soft; a claim change is put to the operator per its `decisions` skill when loaded; without it, a plain lettered question) |
| …several agent sessions to share one GPU host without collisions or deadlocks: a leased lock and queue, shared and exclusive slots, bounded waits | `gpu-sharing` | **current** | nvidia-smi (external, soft; the VRAM reading every grant checks; without it, or another reading command configured, grants refuse unless the host config turns measurement off, and each grant then says it was unmeasured), ssh (external, optional; reaches a GPU host that is not the session's own, the script streamed over it) |
| …to maintain this kit itself (skill authoring, upstream sync, templates) | `kit-dev` | **current** | claude-templates repo (external; `new-project-from-template` scaffolds from it, `update-kit` syncs to it), claude-plugins repo (external; `update-kit` syncs a skill change back to its checkout), claude-sandbox repo (external; `new-project-from-template` bootstraps with its `init-ralph`, `update-kit` syncs to it), claude-expertise repo (external; `update-kit` syncs to it), claude-kit repo (external, optional; `update-kit` syncs its README when it is present), `create-repo` (soft; `new-project-from-template` points at it for a bare repo with a session launched on it), `work-items` (soft; `factor-analysis` files the agreed shape as work items with its skill; without it the items land as a markdown checklist in the analysis, and the result says so), `dev-flow` (soft; `factor-analysis` writes its plan as an `investigate`-format series for `implement` to consume; without it the plan is a plain plan file, and the result says so) |
| …to make Claude good at a specific stack (Goa, Playwright, musubi-tuner, …) | one plugin per stack | **moved** to the expertise marketplace (live at [github.com/kmacmcfarlane/claude-expertise](https://github.com/kmacmcfarlane/claude-expertise)) | — |

Retired: the deprecated plan-execution skill and the three sub-agent definitions used only by
it (Phase 3); the `claude-kit` plugin itself (Phase 6) — its skills are in `kit-dev` and the
other rows above.

Moved out of this marketplace at Phase 2: `goa`, `playwright`, `musubi-tuner` and the
`ai-scripts` plugin, into the `kmac-expertise` marketplace, repo
`claude-expertise`, now live at
[github.com/kmacmcfarlane/claude-expertise](https://github.com/kmacmcfarlane/claude-expertise).
Install them from there: `claude plugin marketplace add kmacmcfarlane/claude-expertise`.

## Where does a new thing go?

The contributor decision tree. Answer in order; the first match wins.

1. **Does it alter harness behavior?** Hooks, a status line, `settings.json` writes,
   background state. → It belongs *only* in a plugin whose stated aim is that behavior
   (today `context-guard` for the context system, `statusline` for the status line's
   footer and the agent panel's sub-agent rows (`subagentStatusLine`), `statusline-hub`
   for the status-line slot and its setting, `sandbox` for the checkout/worktree guard).
   Never bolt it onto a knowledge skill (principle 3).
2. **Is it content** — knowledge, procedures and helper scripts for a domain or tool, "make
   Claude good at X"? → Expertise family, which now lives in its own marketplace
   (`kmac-expertise`, repo `claude-expertise`) — not this repo. Scripts are fine; never hooks or
   settings.
3. **Is it for LLM chat sessions in a web UI, not a coding harness?** → the `chat` family
   (home under review).
4. **Otherwise, it is a harness capability.** Find the aim it serves in the placement table
   in [CLAUDE.md](CLAUDE.md) and add it to that plugin's current home.
5. **No existing aim fits?** New aim → new plugin (principle 6). Do not stretch a
   description. Write the catalog row first — if you cannot write the one-clause aim, the
   thing is not yet one plugin.

Every plugin in the aim→home table now exists on disk, so the home the table names is the
home you write to. If a future phase ever plans a move again, write to the **current** home
until that phase lands — a planned destination is never a place to put files today.

Cross-plugin cooperation follows principle 4. The work-items ↔ backlog bridge is the pattern
to copy for its coupling: it is two explicit commands (`wi export/import --format
backlog-yaml`) with no runtime link to `ralph`, and they fail loudly on missing input rather
than degrade. That is no conflict with principle 4: an explicit command the user ran is not a
degraded path, so its loud failure is the honest answer, not a lost result.

## Naming practices

Folded in from the naming research lane (2026-09-02).

### Rules

1. **Aim-named.** The name completes "install this if you want ___" — the aim, not the
   implementation (`context-guard`, not `hooks-bundle`). Marketplaces are named for their
   family, not their host.
2. **kebab-case, short, sayable.** Two words where possible. It must survive being said
   aloud in "install X" and typed into a `/plugin` search.
3. **No redundant `claude-` prefix** on plugin names — everything here is for Claude, so the
   prefix carries zero bits inside a marketplace. Repo names may carry it for GitHub
   discoverability (`claude-plugins`).
4. **Never reuse a retired name for a different aim.** Data dirs and muscle memory outlive
   the retirement.
5. **Prefer the operator's established term over an abstract synonym** when the audience is
   this ecosystem's users (`ralph` over `autonomy`; `work-items` over `work`).

### Why names are API here

Rename cost, worst first:

| Identifier | Embeds into | Rename cost |
|---|---|---|
| marketplace `name` in `.claude-plugin/marketplace.json` (`kmacmcfarlane`) | every plugin-data dir, as the suffix in `<plugin>-<marketplace>` | **FROZEN — never rename.** Every plugin's data dir, and every absolute path written from one, breaks at once |
| plugin name | `plugins/data/<plugin>-<marketplace>/`, absolute paths written into `settings.json`, hook state dirs | High — e.g. a status line entry points at a plugin-data path that a rename orphans |
| repo name / marketplace add-URL | each machine's marketplace registration | Medium — GitHub redirects renamed repos; re-adding is one command |
| skill name | prose references and `/name` muscle memory | Low |
| files inside a plugin | nothing external, when a stable-path symlink mediates | Cheapest |

**The marketplace `name` field `kmacmcfarlane` is frozen.** It suffixes every plugin-data
directory. Nothing in this repo may propose changing it.

### Renaming a plugin, when it must happen

1. Add the new-name plugin to `marketplace.json`; the old entry stays for one release.
2. Ship a legacy migration on `SessionStart`: detect the old data dir or marker, rewrite any
   settings entries the plugin owns, create fresh symlinks.
3. Dual-read old state dirs for a transition window; write only to the new ones.
4. Per machine: install the new plugin, start one session so the migration fires, verify,
   then uninstall the old one.
5. Delete the old marketplace entry the following release.

### Current name status

The plugin names above (`context-guard` — shipped at Phase 1, its data dir and settings path
now live state; `dev-flow` — shipped at Phase 3, its librarian store at `${CLAUDE_CONFIG_DIR}/claude-kit/librarian/` live state, not keyed by the plugin name; `work-items` — shipped
at Phase 4, no state of its own, though `wi` stores in consuming repos are not affected by a
rename; `statusline` — shipped with item 3c48, its data dir and settings path live state from
first install; `sandbox`, `ralph`, `kit-dev`, `create-repo`) and the `chat` family's home are
**provisional**, adopted so work can
proceed, and confirmable or changeable at operator review. Names that have shipped state
(a data dir, a settings path) are changed only via the rename procedure above.

The second marketplace's name, `kmac-expertise`, and its repo, `claude-expertise`, are
**confirmed** by the operator (2026-12-16), not provisional.

`statusline-hub` is **confirmed** by the operator, not provisional: the dispatcher puts it
into a data dir and the `statusLine` command path, so it was chosen once, before it shipped.
Since owner mode (F2) those are live state, as are its registry path
(`~/.claude/statusline-hub/hooks.d/`) and its segment drop dir
(`~/.claude/statusline-hub/segments/`, with each provider's file name), which other plugins
write to.

`operator-interaction` is **confirmed** by the operator (2026-09-23), chosen for its scope: the
interface and flow between agent and human operator. It ships no state yet (no data dir, no
settings path). Its first skill's name, `decisions`, is **confirmed** by the operator (2026-09-24).
Its second skill's name, `plain-names`, is **confirmed** by the operator (2026-09-29).
Its third skill's name, `decision-page`, is the operator's (2026-10-01, in place of
decision-pyramid).

`research` is **confirmed** by the operator (2026-10-29, decision 376 (a)), with every skill
and agent name kept from dev-flow (`/research:research`, `/research:research-deep`,
`/research:research-refine`, `/research:research-prune`,
`/research:chain-of-verification`; agents `research:research-lane`,
`research:research-lane-deep`, `research:research-verifier`). It ships no state: no data
dir, no settings path.

`ownership` is **confirmed** by the operator (2026-10-09, decision 187), and so is its skill's
name, `claim-md`. `CLAIM.md`, the file each repo writes, is the operator's term. The plugin
ships no state: no data dir, no settings path.

`gpu-sharing` is **confirmed** by the operator (2026-12-18, decision 412 (a)), with its skill
`gpu-sharing`, its script `gpu_share.py`, its default state dir
`${XDG_STATE_HOME:-$HOME/.local/state}/gpu-sharing` and its override variable
`GPU_SHARING_DIR`. The state dir and the variable are API on each GPU host. It ships no data
dir and no settings path.

## Plugins today

What is installable from this marketplace right now.

### kit-dev

Maintainer tooling for this ecosystem itself — authoring skills, scaffolding projects from the
templates, syncing work back upstream. Install it if you *develop* the kit; you do not need
it to use the kit.

| Skill | Description |
|---|---|
| `create-skill` | Bootstrap a new Claude Code skill from a description, routed to its plugin by aim |
| `factor-analysis` | Analyze how a repo, plugin, or toolset should be factored into coherent standalone pieces |
| `new-project-from-template` | Create a new project from a claude-templates template |
| `update-kit` | Sync skills and workflow files upstream to claude-templates / claude-plugins / claude-expertise / claude-sandbox |

`create-skill`, `new-project-from-template` and `update-kit` need nothing else here.
Their external repos: `new-project-from-template` scaffolds from claude-templates and
bootstraps with claude-sandbox's `init-ralph`; `update-kit` syncs to the claude-templates,
claude-plugins, claude-sandbox and claude-expertise checkouts it finds beside the project,
and the claude-kit umbrella repo's README when that is present, and says which parts it
skipped for a repo it cannot reach.
(`librarian-mode` lived here until it moved to `dev-flow`, whose aim it serves.)
`new-project-from-template` points at the `create-repo` plugin for a bare repo with a
session launched on it; `create-repo` uses it, when present, to scaffold a template.
`factor-analysis` lands its result through two soft dependencies: it files the agreed shape
as work items with the `work-items` plugin's skill, and writes its plan as an
`investigate`-format series (`dev-flow`) for `implement` to consume. Without `work-items`
the items land as a markdown checklist in the analysis; without `dev-flow` the plan is a
plain plan file; either way the result says which fallback ran.

`plugins/kit-dev/` is what remains of the old kitchen-sink plugin after the factoring: its
`hooks/`, `checkpoint` and `install-statusline` went to `context-guard` (except the checkout
guard, which went to `sandbox` with the convention it enforces; the status line and
`install-statusline` have since moved on to `statusline`); the plan-first
lifecycle skills to `dev-flow`; the `work-items` skill to `work-items`; the `sandbox` skill to
`sandbox` and the backlog trio to `ralph`; `goa`, `playwright` and `musubi-tuner` to the
`kmac-expertise` marketplace; its `agents/` directory and the deprecated plan-execution skill they
served were retired with the `dev-flow` move. The `claude-kit` *plugin* name is retired — the
separate umbrella **repo** `kmacmcfarlane/claude-kit` keeps its name and is unaffected.

### dev-flow

A plan before you code. Investigate a problem into a reviewed plan series under
`.claude-sandbox/investigations/<slug>/`, then carry that series to verified code — by hand,
or through `dev-cycle`, which takes one change from plan to merge through sub-agents (a
routed implementer in its own worktree, a review gate with a capped fix loop, the repo's
checks, a local merge on the user's say-so). For a new project or a large new aim,
`foundation` comes first: discovery (has someone built this already?), requirements,
architecture and a phased plan, each behind a review gate, whose features `dev-cycle` then
builds. The charter lands in the repo after the requirements gate, and the architecture docs
and ADRs after the architecture gate, each as a reviewed `dev-cycle` build; `dev-cycle` can
also drive the foundation itself, as one run on its umbrella item with each phase and each
landing in its own capped pair. Plus `deep-investigation`, a multi-agent fan-out that feeds an investigation
series (its lanes and verifier come from the `research` plugin), and a standing librarian
that takes custody of a repo's work: it files every request, factors it, and dispatches
each piece through `dev-cycle` with its own bindings (its Scope, checks and decision
channel), then reports what landed.

| Skill | Description |
|---|---|
| `investigate` | Research a problem and write a reviewed plan to an investigation series |
| `implement` | Carry out an investigation series — plan, build, verify, record the outcome |
| `dev-cycle` | Carry one change — a work item, a plan, or the conversation — from plan to merge through sub-agents: route by model tier, build in a worktree, review with a capped fix loop, run the checks, land |
| `foundation` | Lay a new project's or a large new aim's foundation before its first feature — discovery spikes (prior art: build, extend or adopt), requirements, architecture and a phased plan, each phase ending in a review gate, with named moves to reopen a phase, hold a question, factor an aspect out or probe ahead |
| `deep-investigation` | Multi-agent research fan-out — strategy doc, lanes on a cheap model, one-pass synthesis |
| `librarian-mode` | Standing single-writer custodian of a repo's custody layer — a marketplace's shared agent layer, or whatever scope an operator opts a repo in with: file, factor, route by model tier, delegate to worktree agents, review, land, report |

Which dev-flow skill:

| Skill | Use it when… | Not when… |
|---|---|---|
| `investigate` | a scoped bug or feature needs a plan: one session reads the code, settles requirements with you, writes the series | the question is a broad landscape (`deep-investigation`) |
| `foundation` | a new project, or a large new aim, has no requirements yet: discovery (build, extend or adopt), requirements, architecture and a phased plan, each gated by a checklist, a fresh reviewer and your approval where it is yours | the work is a scoped bug or feature (`investigate`), or could be described in one sentence |
| `deep-investigation` | a broad, open-ended question needs many sources: recon, a strategy doc, cheap-model lanes against a fixed contract, one synthesis | the problem is a scoped bug or feature (`investigate`) |
| `implement` | a finished investigation series is ready to build, hands-on in this session, fanning out to worktrees when the plan does | there is no plan yet (`investigate`), or you want the build delegated and reviewed (`dev-cycle`) |
| `dev-cycle` | one change — item, series, plan or this conversation — should go to merge through a sub-agent build and a review gate | one session should own every change to the repo (`librarian-mode`) |
| `librarian-mode` | one standing session should take custody of a repo's whole stream of work | the work is a one-off change (`dev-cycle`, or a worktree and a PR) |

The research family (`research`, `research-deep`, `research-refine`, `research-prune`,
`chain-of-verification`) and its three agents moved to their own plugin, `research`, by
operator decision 367 (a) (2026-10-29), superseding the 2026-09-22 decision that kept them
here (their lanes, verifier and run record being the superset of `deep-investigation`'s, one
plugin letting the two share references). That decision stays on record, superseded.
`deep-investigation` stays in `dev-flow` and reaches the `research` plugin at run time
(below); making it a thin caller over `research` is a separate change.

The plugin ships eleven agents, each pinned to one model and one effort: one role and one
effort per file, so a role that needs a second effort has a second file, and the per-call
model moves a file across models. All eleven are the dev cycle's role workers:

| Agent | Pin (model, effort) | Role |
|---|---|---|
| `scribe` | sonnet, low | a helper with no judgement on its dispatch line: renders a card, fills a brief template, summarises given text |
| `scout` | sonnet, medium | answers read-only with `file:line` or URL evidence, and says "could not determine" rather than guess |
| `implementer` | sonnet, medium | builds one change in its worktree: sonnet for the canonical mechanical kinds in a kit repo and for wording and docs elsewhere, opus by per-call model for everything else |
| `implementer-critical` | opus, high | builds one change the operator called critical |
| `implementer-deep` | opus, xhigh | builds one change, only for an item the operator pinned to effort xhigh |
| `planner` | opus, high | writes or revises an investigation series |
| `planner-deep` | opus, xhigh | the same, for an item pinned to effort xhigh or a plan round that routing sends to xhigh |
| `reviewer` | opus, high | reviews a change or a plan in a fresh context and returns a verdict |
| `reviewer-light` | opus, medium | the same, only for fact and docs changes in the home-network and product-docs repos |
| `cross-checker` | fable, high | cross-checks work after its opus review, only on the operator's yes to routing's offer |
| `cross-checker-deep` | fable, xhigh | the same at xhigh, at the stages routing names |

`dev-cycle` and `librarian-mode` dispatch them by the `dev-cycle` skill's model routing, with
the model passed on every call, and a standalone `foundation` run dispatches `reviewer`
at each phase gate; none is for direct use. A session that has not loaded an agent
file yet (it needs a plugin update and a restart) falls back to `general-purpose` with the
routed model, at the session's own effort. A dispatch under an operator's effort pin asks
first; one under a model pin alone falls back the same way, since the routed model keeps
that pin. Their bodies are minimal, the role only, since the prompt is the brief; `scout` alone adds a short
read-only evidence contract. The eleven names are **provisional** pending operator review.

Soft dependency on `research`: `deep-investigation` runs its lanes on that plugin's
`research-lane` agent and verifies on its `research-verifier`, routed by its `research`
skill's profiles, and applies its scan floor, sheet check and held-path rules. It finds the
plugin at the start of its Step 1 (`references/research-peer.md`): the install record, then
the cache, never a path in the working checkout (this kit's own included), so the scanner is
always the installed copy's. Without it, `deep-investigation` asks Step 1 as
a plain list, writes its strategy doc and stops before the first lane, saying so with the
install line once, and resumes from the strategy doc once the plugin is installed.
`foundation` runs its discovery spikes (prior art first: build, extend or adopt) and any fact a
phase rests on through its `research` skill, and without it looks them up in-session, says
research was not run and hints once. `dev-cycle`'s routing and resume name the
research routing and record lines. The `research` plugin's `chain-of-verification`
dispatches this plugin's `scout`.

Soft dependency on `work-items`: the flow threads work items through `wi` when a store is
present, and degrades to plain investigation series when it is not; `dev-cycle` then keeps
its record in the session scratchpad. Every skill, `foundation` included, finds `wi` by the
same lookup (the installed plugin's copy, never the working checkout's); with a store but no `wi`,
`investigate` and `implement` say the item was not updated. A `deep-investigation` run that
dispatches an agent files a `spike` item tagged `research-run` (or adopts one named by
`--item`), by the `research` plugin's rules, and records its dispatches on it; without a
store, or inside a sub-agent, the lines go in its strategy doc.
A `foundation` run keeps an umbrella item for the run and a visible phase item per phase,
chained by deps, each holding its gate's decision as a `decision N:` line (holds go on the
umbrella), and files the plan's features under the umbrella after the plan gate; any of
those items dispatched to `dev-cycle` runs the umbrella's one record. Without a store, or
without `wi`, it keeps them in the series (its Foundation block holds the holds) and the
Report lists the features to file.
`librarian-mode` drives `wi` throughout, found through
the installed plugin's copy, never the working checkout's, this kit's own included; without
one it stops at start and says to install `work-items`. Soft dependency on
`statusline-hub`: when `librarian-mode` or `dev-cycle` cannot dispatch a `model: fable`
pin to fable, it reads the exhausted usage window's reset time from the sensor record the
hub writes on every status-line render (installing `statusline` brings the hub), and puts
it in the question to the operator; without it the reset time is unknown and the question
names none. `librarian-mode`'s quota sense reads its five-hour and weekly usage from the
same record, and `dev-cycle`'s guard on the finish round past the fourth review reads the same
weekly usage through the quota sense; without a reading that round is asked. External soft
dependency on `agent-analytics`: when its sampler's sink
(`${CLAUDE_CONFIG_DIR}/agent-analytics/samples/`, the old `claude-analytics/samples/` read
as a fallback during the rename) is live, the quota sense reads it as
usage history; without it the quota sense samples the sensor record itself into
`${CLAUDE_CONFIG_DIR}/claude-kit/librarian/`, and with neither it reports no signal. Soft
dependency on `context-guard`:
`investigate` offers a checkpoint, `/clear`, then implement path when the checkpoint skill
is in the session; `librarian-mode` answers the context gate's advisories with a
checkpoint and weighs its manifest and ledger when it rehydrates, and without it says so
in each conversation's first summary (no checkpoint, no context gate) and keeps the
store's handoffs current at each idle turn and landing.
Without it none of the others fire. Soft dependency on `kit-dev`: the `investigate` and
`implement` retrospectives hand their findings to its user-invoked `update-kit`; without
it the findings stand as the record. `dev-cycle`'s briefs point a skill change's builder
and reviewer at its `create-skill`, from the installed plugin, never the tree under review; without
it they state the authoring rules are the brief's, the repo's and the review checklist's
own. Soft dependency on `create-repo`: `investigate`'s
scoping gate and `foundation`'s Frame point the user at it when the target repo does not
exist yet; without it they name the need and the user creates the repo.
Soft dependency on `sandbox`: `investigate` and `deep-investigation` point to its skill
for the container `mounts:` cascade, `investigate`'s series move follows its sidecar
commit rule, and `investigate` and `implement` point to its worktree-mode section for
worktree details; without it the steps stand as written. Soft dependency on `operator-interaction`:
`librarian-mode` and `dev-cycle` load its `decisions` skill when the session lists it, and
put their decision-channel decisions to the operator per that skill (its content floor,
levels, order, echo and read-back). They load its `plain-names` skill the same way, and
name items to the operator per it: `<plain name> (<tag>)` on their Reports' `changed:`
line and in the librarian's tables. When the operator answers on a page, `librarian-mode`
records the shown and seen times its `decision-page` skill hands over. Without it, the
librarian keeps its numbered
`decisions needed:` list, a standalone `dev-cycle` keeps its own channel
(AskUserQuestion for one decision, a numbered list for several), and the templates'
`<plain name> (<tag>)` stands as the naming rule. `deep-investigation` loads its
`decisions` skill the same way and puts its closed choices per it, through the `research`
plugin's ask section, as text, never a dialog; without it, a plain lettered list in prose.
`foundation` loads its `decisions` skill the same way for its question rounds and gate
decisions; without it, a numbered list for questions and a plain lettered list for a gate.
Soft dependency on `ownership`: `foundation` writes or proposes its phase-1 scope, the
repo's `CLAIM.md`, through its `claim-md` skill when the session lists it (a shape-checked
draft, approved with the requirements gate and landed with the charter after it), and its
architecture gate checks the contracts against the claim's `## Boundaries` and
`## Interfaces`; without it, the claim is read and proposed in the series as a file,
unchecked, and the result says so.

### research

Research a subject into sourced, verified findings, or a single answer into a fact-checked
one. A run picks an intensity whose cost is stated in numbers, fans research lanes out on a
cheaper model when the question needs it, has a verifier that is not the author check
sampled claims against their sources, synthesizes once, and lands the result where the repo
says: a reply, a report file, a run record, or a note in a curated knowledge base.
Fetched content is data throughout: a scan floor and the verifier stand between a lane's
file and anything that reads it.

A repo's research corpus is described for any agent in a `RESEARCH.md` at the repo root:
where its research lands, the shape of each location, and how to look before researching.
Its frontmatter's `kb:` and `runs:` name the default knowledge base and the runs directory; a
`research:` key in `CLAUDE.md` is read only as a fallback where it already exists. Each
knowledge base's `KB.md` stays its charter, and `RESEARCH.md` links to it. The research
skills offer to write the file on a first landing to a tracked location, its summary shown
for approval, and `research-prune` keeps its rows current. No skill writes `CLAUDE.md`: the
report hands over its one pointer line, a plain markdown link rather than an `@` import, so
the file is not loaded into every session:

```markdown
Research: [RESEARCH.md](RESEARCH.md) — where this repo's research lands and its shape; read it before researching or citing research here.
```

| Skill | Description |
|---|---|
| `research` | Research a question into sourced, verified findings — intensity with its cost stated, lanes on a cheap model, a verifier that is not the author, one synthesis, landed as a reply, report, run record or knowledge-base note |
| `research-deep` | The research skill at deep or exhaustive intensity — rounds, a gap gate, an adversarial lane, a forked synthesis |
| `research-refine` | Extend or correct an existing research run — pull a thread, re-check a claim, change scope; a new run that supersedes the old |
| `research-prune` | Curate a research knowledge base — fit check against its charter, propose and execute a rebalance, archive superseded notes, regenerate indexes |
| `chain-of-verification` | CoVe fact-verification pipeline — baseline, verify, revise |

Which research skill:

| Skill | Use it when… | Not when… |
|---|---|---|
| `research` | a question needs a sourced answer, kept or not: quick on its own, or lanes at a stated cost, verified and landed where the repo says | it is a bug or feature in this repo (dev-flow's `investigate`), or a fan-out writing a series' plan (dev-flow's `deep-investigation`) |
| `research-deep` | the question is too broad for one round and the operator has said so | the question is narrow (`research`), or the fan-out feeds an investigation series (`deep-investigation`) |
| `research-refine` | a prior run exists and a thread, claim or scope needs another pass | there is no prior run (`research`) |
| `research-prune` | a knowledge base is strained: rebalance, archive, re-index | new research is wanted (`research`) |
| `chain-of-verification` | a factual answer must be right: baseline, independent verification, revision | the prompt has no falsifiable factual content, or speed matters more than accuracy |

The plugin ships three agents, each pinned to one model and one effort: `research-lane`
(sonnet, effort medium — gathers evidence for one lane and writes one findings file to a
fixed shape), `research-lane-deep` (opus, effort high — the same lane and body, for the
adversarial lane of an exhaustive run) and `research-verifier` (sonnet, effort low — checks
sampled claims against their sources and scores the run). Their contract lives in the agent
body, so every dispatch loads it. The research skills, `chain-of-verification` and dev-flow's
`deep-investigation` route by the `research` skill's own profiles
(`references/intensity-and-routing.md`), shaped like dev-flow's dev-cycle routing but a
separate home, with the model passed on every call. A session that has not loaded an agent
file yet falls back to `general-purpose` with the agent body pasted. The three names, and
every skill name, kept their dev-flow names; only the prefix changed.

Soft dependency on `work-items`: the research skills and `chain-of-verification` find `wi` by
the same lookup (the installed plugin's copy, never the working checkout's; a resumed run
never runs the `wi:` line its brief stores), and a run that dispatches
an agent files a `spike` item tagged `research-run` (or adopts one named by `--item`) and
records its dispatches on it; without a store, or inside a sub-agent, the lines go in the
run's brief or report. Soft dependency on `statusline-hub`: the research skills read the
five-hour and weekly usage from its sensor record (installing `statusline` brings the hub)
to pick an intensity that fits; without it they ask. Soft dependency on
`operator-interaction`: the research skills load its `decisions` skill when the session lists
it and put their intensity, round and other asks per it, as text, never a dialog; without
it, each ask is a plain lettered list in prose. Soft dependency on `context-guard`: the
research skills checkpoint before synthesis when its checkpoint skill is in the session.
Soft dependency on `dev-flow`: `chain-of-verification`'s checks run on its `scout` agent,
and on `general-purpose` without it; the deep lane steps down to `research-lane` on opus
below the quota reserve read from its `librarian-mode` quota sense (found by the install
record, then the cache, never the working checkout), and without it reads as
not below; destination rule 4 lands a run in an `investigate` series when one is in play,
keyed on the series directory on disk, so it holds without the plugin.

### work-items

Repo-durable work items — one markdown file per item in `.work-items/` at the repo root
(git-ignored by default; tracked on request), `status:` authoritative, files never moved on
completion, so they survive sessions (and machines and collaborators when tracked) and merge
cleanly.

| Skill | Description |
|---|---|
| `work-items` | `wi` — ready-ranked queue, atomic claims, handoff blocks, TODO.md importer, backlog-yaml bridge, `wi estate`, the read-only sweep of every repo's store beside this one, and `wi install-launcher`, an opt-in `wi` command for your own shell |
| `work-review` | On-demand, read-only review of the work items across your repos: security items first, each repo's state in plain words, the decisions waiting on you, and what to do next with the reason — never scheduled, and it never answers another repo's decisions |

`wi install-launcher`, run on request, copies a small launcher to `~/.local/bin/wi` that
follows plugin updates. It refuses to overwrite a file it did not make, never edits shell
startup files, and prints how to remove it. Agents keep running `wi` by its absolute path.

It also carries the **work-source provider interface**
(`plugins/work-items/skills/work-items/references/provider-interface.md`): the eight-verb
contract over pluggable work sources, its exit-code and canonical-state conventions, and the
per-provider capability table. The two providers described today are the `wi` store and
`backlog.yaml`; remote trackers are a documented mapping pattern, not an implementation. The
document itself is the registry — there is no machine-readable descriptor, by decision.

The `backlog.yaml` provider's own skills (`backlog-yaml`, `backlog-entry`,
`backlog-grooming`) live in the `ralph` plugin; the bridge
(`wi export/import --format backlog-yaml`) works without that plugin: two explicit commands
with no runtime link to `ralph`, which fail loudly, never silently, when there is no `wi`
store or when `import`'s input file or YAML parser is missing.

Soft dependency on `statusline-hub`: `work-review` adds a quota line, and weighs its advice
by the five-hour and weekly usage, from the sensor record the hub writes on every
status-line render (installing `statusline` brings it); without it the review says it has
no quota reading. Soft dependency on `operator-interaction`: a decision `work-review` puts
to the operator follows its `decisions` skill, and the overview names items per its
`plain-names` skill, when the session has them; without it, a numbered list for a decision,
and the review's own plain-words rule for names.

Tests: `cd plugins/work-items/skills/work-items && python3 -m unittest discover -s tests -q`.

### context-guard

Survive the finite context window. Registers the context-gate hooks, the reasoning ledger and
session rehydration — one of the plugins here whose aim *is* harness behavior (the others
are `statusline`, for the status line, `sandbox`, for the checkout guard, and
`statusline-hub`, for the shared status-line slot).

| Skill | Description |
|---|---|
| `checkpoint` | Land a long session's state before compaction or a handoff (`continue` or `handoff`); writes the session's rehydration manifest, prints its absolute path, and for a handoff the commands to continue |
| `usage-report` | Token spend from the local transcripts, read-only: `report` prints totals and tables by served model, requested dispatch tier (the main session as `main`), UTC day, session and dispatch, in tokens by class, Opus-equivalent tokens and a list-price estimate (not a bill), with `--since`, `--all`, `--flat`, `--json` and a reconciliation step against `/usage`; `item` reads one work item's share of the weekly quota per phase by the agent ids on its record |

It also carries `hooks/` — the depth gate, its mid-turn check (`PostToolUse`, advisory
only), the ledger, the SessionStart rehydration, and `gauge.json`, the thresholds and labels
it publishes for the status line — with its unit tests
(`cd plugins/context-guard/hooks && python3 -m unittest discover -s tests -q`). The
`usage-report` skill has its own suite:
`cd plugins/context-guard/skills/usage-report && python3 -m unittest discover -s tests -q`.

The rehydration manifest is one file per session, in the config dir, never in a repo:
`${CLAUDE_CONFIG_DIR:-~/.claude}/claude-kit/handoff/<sid>/HANDOFF.md`, whose path
`hooks/handoff_path.py --path` prints (a lookup, not a registered hook); the checkpoint
drafts it in the session scratchpad and `hooks/mark_checkpoint.py --from` installs it
there. It is re-injected
in full only into a session that owns that version: its author, a fork or `/clear`
successor it links, or a session that read a handoff manifest in full. A `HANDOFF.md` of
the old layout (`.claude-sandbox/` or the repo root) is still read, never written.

Soft dependency on `statusline-hub`: the sensor record it writes on every status-line render
(as the `statusLine` command, or through its tee from another renderer; installing
`statusline` brings the hub) gives the gate exact depth, and the weekly reading for
`usage-report`'s share of a week (without it the item mode shows Opus-equivalent tokens). Without it the gate derives the window itself, from documented and observed rules applied to the
transcript's model line and the `CLAUDE_CODE_*` window variables (`hooks/window_rules.py`).
A hard block needs an exact depth, or a derived one whose every input was observed; a derived
window that depends on something a hook cannot see (betas, a 3P provider or gateway, an
unknown model, a pending model switch, a credits error it cannot rule out for this process, an
auto-compact window a hidden settings layer could change) only warns, and so does a depth
inferred from the transcript. With the status line present its reading wins and cross-checks
the derived window. `CONTEXT_GUARD_DERIVE=off` turns derivation off. `context-guard`
never writes `settings.json`, and no longer ships a copy of the status line: a `statusLine`
entry that still points at its old copy draws nothing. `statusline-hub`, when installed
(installing `statusline` brings it), takes such an entry's slot over (see the
`statusline-hub` section).

Soft dependency on `work-items`: with a work-item store in the repo, the checkpoint fills
the manifest's `items:` and appends open-item residue with `wi`, found in the installed
plugin's copy, never in the working checkout or a sibling repo the checkpoint routes to;
with a store but no `wi`, the residue stays in the manifest and its `Next` says the items
were not updated; with no store, both are skipped.
Rehydration reads the store's item files to name dead claims, and its stale-`Next` line
says to run `wi prime` only when a store exists.

Soft dependency on `dev-flow`: `usage-report`'s item mode sums the spend of the agent ids
`dev-cycle` records on a work item (its `agent:` lines, split by its `target:` lines; an
older record's `budget:` lines too); without it an item carries none, and the item mode
has no spend to report. Soft dependency on `research`: the item mode also sums the `agent:` lines its research skills,
`chain-of-verification` and dev-flow's `deep-investigation` lanes record on a work item,
bucketed as research; without it an item carries none of those. The rest of
`usage-report`, and the context system, run the same without either. The checkpoint's
references and tests name `dev-flow` skills only as examples of a manifest's resume
command, and the ledger pointer counts a write under an `investigations/` path, dev-flow's
series home, as a pointer.

Upgrading from `claude-kit`: install `context-guard` for the context system. For the status
line, install `statusline`: the `statusline-hub` it brings takes over the old entry once the
footer has registered.
Hook state stays in `~/.claude/claude-kit/` (a historical directory name,
kept deliberately — renaming it would be a migration for cosmetics). See
[Migrating from `claude-kit`](#migrating-from-claude-kit) for the whole-machine checklist.

### statusline

An always-on status line: a one-line footer with context left (bar, percent, tokens), plan
usage limits with reset countdowns (Pro/Max), model, effort and session name — the plugin to
hand a coworker who wants the footer. It draws through `statusline-hub`, which installs with
it.

| Skill | Description |
|---|---|
| `install-statusline` | The coworker install; hands moving, removing or replacing the status line to `/install-statusline-hub` |

It writes no settings. On every session start its SessionStart hook registers the footer as
the hub's first display hook (`~/.claude/statusline-hub/hooks.d/statusline.json`, per the
hub's hook contract), and the hub, which owns the `statusLine` slot, runs it on every render.
A slot that an earlier version of this plugin installed keeps running the footer directly
until the hub takes it over, once, after the footer has registered: the footer draws on both
sides of the change, and nothing moves the slot back. The hook also prunes sensor files older
than 30 days.

It also draws the agent panel's sub-agent rows (`name · 43% 86k/200k · opus-5-5·high ·
description`): each agent's context fill, exact from its sidechain transcript
(`<session>/subagents/agent-<id>.jsonl`, read incrementally), else Claude Code's own token
count marked `~`, then the model and effort the row's payload gives (either left out when
absent). That ships as the
`subagentStatusLine` default in the plugin's own `settings.json`, the lowest settings layer,
so no settings are written and a user-set `subagentStatusLine` always wins. Known limitation:
the footer always shows the main session's context and does not follow a sub-agent opened
from the panel, because Claude Code does not tell a status-line command which agent is in view
([anthropics/claude-code#76863](https://github.com/anthropics/claude-code/issues/76863),
closed not planned); the agent's fill is in its panel row.

It also carries `hooks/` — `statusline.py` (the renderer; with `--segment`, as the hub runs
it, it writes no sensor record, since the hub already did; run directly, as the older entry
does, it writes the record itself), `subagent_statusline.py` (the sub-agent rows),
`sensor.py` (the sensor record's writer, its pruning, and the gauge policy) and
`session_start.py` (the hook registration and prune above), after the `current-hooks` link
command that keeps an older entry's path current, and the path the `settings.json` default
names (plugin settings cannot use the plugin's path variables) — with its unit tests
(`cd plugins/statusline/hooks && python3 -m unittest discover -s tests -q`). The data
contract both ways is `skills/install-statusline/references/sensor-contract.md`; its
`test_contract.py` checks parity with `context-guard` whenever both sit in this repo.

Hard dependency on `statusline-hub` (principle 4): the footer has no function without it.
This plugin no longer installs a status line of its own, so without the hub nothing runs the
footer. `/plugin update` of a version from before the dependency does not install the hub
(a Claude Code bug), so the hook checks Claude Code's install records: with no
`statusline-hub` there, it says once to run `/plugin install statusline@kmacmcfarlane`
again. Soft dependency on `context-guard`: when it is installed and active in the session,
the gauge colours by its published thresholds and shows its epoch and `checkpoint DUE` /
`HARD gate` labels; without it, default thresholds, no epoch, no labels, and nothing is
written outside `~/.claude/statusline/` and the hub's registry.

### statusline-hub

The status-line slot, shared. Claude Code has one status-line slot, and the JSON it hands that
slot on each render is the only live source of exact context depth and plan usage. The hub
makes that slot shareable, two ways:

- **Owner mode.** The hub is the `statusLine` command. Each render it writes the sensor
  record first (`~/.claude/statusline/sensor/<session>.json`, the same file, format and rules
  as the `statusline` plugin's writer), then runs the hooks other plugins register in
  `~/.claude/statusline-hub/hooks.d/` and reads the segments other tools drop:
  - **display** hooks run in parallel under hard timeouts, with a last-good cache, and
    their sanitised text is joined into the line;
  - **record** hooks get the raw payload byte for byte, detached, and never block the
    render;
  - an optional health file per hook adds one warning glyph when that hook is failing;
  - **segments** other tools drop as small JSON files in `~/.claude/statusline-hub/segments/`
    (no registration, no code run) join the line, sanitised and capped; when `COLUMNS` says
    the line is too wide they go first, the lowest priority first.
- **Embed mode.** Another renderer keeps the slot and runs `hooks/tee.py`, which writes the
  same record and prints nothing. The tools that read the record (`context-guard`'s exact
  depth, `dev-flow`'s rate-limit reset times) work there too.
- **Wrap mode**, only on the user's consent (`/install-statusline-hub --wrap`), and only
  for a status line in the user settings, never a project's. The hub owns the slot and
  runs the user's previous `statusLine` command on every render. Its
  output shows first, then the display hooks, and the record is written as in owner mode.
  A slow command is shown from the render after (a last-good cache) and killed at 5 s, and
  a failing or hung one costs only its own output. The previous entry is kept in the hub's
  private `wrap.json`, never printed, and `--unwrap` puts it back byte for byte. Unwrap
  before uninstalling; after an uninstall, reinstall and unwrap.

| Skill | Description |
|---|---|
| `statusline-hub` | Wire the tee into a ccstatusline Custom Command widget, a Starship `custom` module, or a shell wrapper around an existing status line; the hook contract for plugin authors (`references/hook-contract.md`) |
| `install-statusline-hub` | Optional: put the hub in another scope, remove it, replace a status line another tool set, or wrap one and unwrap it; list registered hooks, why any is skipped, and their health, and the segments in the drop dir |

It sets itself up. On the first session its SessionStart hook takes a free `statusLine` slot
where the plugin is enabled (the same scope rules as `statusline`: user settings, or a
project's git-ignored `.claude/settings.local.json`) and says so in one line. It never writes
over a status line another tool set: it says so once, in a line that asks whether to wrap
it and points at embed mode and the installer; it never wraps on its own. It restores its
entry when a stale session's settings write drops it (or, while wrapping, writes back the
pre-wrap entry), except in a project settings file git tracks, which it never writes on its
own, and never
re-adds one the user removed, including a `statusline` footer removed before the hub
arrived. It leaves the `statusline` plugin's footer in place until that plugin registers as
a hub display hook (its first session start), then takes the slot over once, with the footer
drawing through it. When it refuses every registered hook for a reason that lies with its
directories (a config dir inside a git repository, say), it says so once. The same hook
prunes sensor records older than 30 days (the tee's included), dead hook manifests (not
refreshed for 14 days), segment files no render will show again, stale caches and logs.

Soft dependency on `statusline`: its footer is the hub's first display hook. The hub also
reads the `owner.json` marker an earlier `statusline` version left, its `enabledPlugins`
entry and its `statusLine` command, but only to leave the footer alone until it registers
as a hub display hook, and then to take over its slot (or an older copy's, from
`context-guard`'s or `claude-kit`'s data dir). Without `statusline` there is nothing to wait
for: the hub takes a free slot straight away, or an older copy's slot once that copy's
plugin is gone or no longer ships it, drawing only the hooks others register.

Soft dependency on `context-guard`, by path only: a `statusLine` entry still naming the
status-line copy `context-guard` once shipped, in its data dir, counts as an older footer
entry. While that copy still draws, the hub says once that installing `statusline` lets it
take over; once it draws nothing (`context-guard` gone, or a version that no longer ships
it) the hub takes the slot. The hub reads nothing else of `context-guard`'s.

It carries `hooks/`, with its unit tests
(`cd plugins/statusline-hub/hooks && python3 -m unittest discover -s tests -q`):
- `hub.py`, the owner-mode render;
- `registry.py`, the manifests, their trust checks, config, health, output hygiene and the
  segment drop dir;
- `tee.py`;
- `owner.py` and `session_start.py`, the settings entry and the first-run, heal and takeover
  logic;
- `housekeeping.py`, the prune.

`tee.py`'s writer and `housekeeping.py`'s sensor prune are vendored copies of
`statusline`'s (a plugin may not import another's code). `tests/test_parity.py` and
`tests/test_vendored.py` fail when a copy drifts, whenever both plugins sit in this repo.
`owner.py`'s settings write began as a copy of `statusline`'s too; since that plugin stopped
writing settings it lives here only. `tests/test_handover.py` runs both plugins' session
starts together through the slot's handover. `tests/test_wrap.py` covers wrap mode.

### sandbox

Isolated execution for Claude Code sessions. Configure, bootstrap and troubleshoot
`claude-sandbox` containers — the config cascade, the child Dockerfile, host-access flags,
volume mounts and launch failures — and follow the checkout/worktree convention the launcher
implements (process stays in the checkout, work goes in a worktree). Standalone: no dependency
on any other plugin here.

| Skill | Description |
|---|---|
| `sandbox` | claude-sandbox Docker setup, config, troubleshooting, and the checkout/worktree convention |

It also carries `hooks/` — `checkout_guard.py`, a PreToolUse guard that denies `Edit`/`Write`/
`MultiEdit`/`NotebookEdit` on git-tracked files when the session's cwd is a main checkout, the
direction the harness's own worktree guard does not cover. Enforcement is on wherever the plugin
is installed; the per-repo opt-out is a set of `allow`/`deny` path rules in a
`.claude/allow-checkout-edits` file (the last matching rule wins over an implicit first `deny *`;
an empty or broken file allows nothing, and agents cannot edit it) or
`SANDBOX_ALLOW_CHECKOUT_EDITS=1` in the environment (`CLAUDE_KIT_ALLOW_CHECKOUT_EDITS=1` is still
honoured as a deprecated alias, so existing env files keep working). Every git failure fails open;
the rules file fails closed. Beside it, `checkout_notice.py`, on SessionStart and SubagentStart,
puts one factual paragraph into the context of each session and sub-agent whose cwd is a main
checkout the guard is on for, before its first edit: what the guard denies, the worktree routes,
and that Bash writes are not checked; it shares the guard's predicate and prints nothing when the
guard is off or the rules allow every file. The paragraph ends with the guard's status command,
`checkout_guard.py --status [--cwd DIR] [--path FILE]`, which asks the same predicate from a
shell and prints one line: `on main-checkout <top>` or `off <why>`, or with `--path` the file's
`allowed`/`denied` verdict and its code, from a frozen word list. Unit tests:
`cd plugins/sandbox/hooks && python3 -m unittest discover -s tests -q`.

### ralph

Unattended agent loops over a backlog. The `backlog.yaml` workflow a ralph run consumes:
CLI-mediated reads and writes, entry authoring, and the human grooming pass that closes work.

| Skill | Description |
|---|---|
| `backlog-yaml` | `backlog.yaml` management via the `backlog.py` CLI |
| `backlog-entry` | Create backlog entries (stories, bugs, refactoring) in `backlog.yaml` |
| `backlog-grooming` | Conversational backlog grooming and UAT review |

Requires the `claude-sandbox` tool (external): the loops run inside its containers, and
`backlog.py` itself is seeded per project by `claude-sandbox init-ralph` (canonical in the
claude-sandbox repo, not shipped here). Soft dependency on `sandbox`: its skill bootstraps
and troubleshoots those containers; ralph's skills never call it, so without it nothing in
ralph changes. Soft dependency on a work source through the **work-source interface**
documented in `work-items` — `backlog.yaml` is the default provider for unattended runs, and
the `wi` bridge is two explicit `wi` commands, run on demand, with no runtime link from ralph.
`backlog-yaml` finds `wi` in the installed plugin's copy, never the working checkout's;
without it, it runs neither command and says the two were not synced.

### create-repo

Start a new repo for a thread of work you will pick up later, and hand it to an agent
session. The skill resolves the path (beside the current repo by default, confirmed with
you), creates the directory, runs `git init -b main`, seeds a README naming the thread's
purpose, runs `claude-sandbox init --yes` (so the repo inherits the workspace's sandbox
config) and makes the first commit. It then gives you one copy-paste command that launches
the session in your own terminal with a bootstrap prompt: write the repo's `CLAUDE.md`, then
run the thread's first investigation.

| Skill | Description |
|---|---|
| `create-repo` | Bootstrap a thread repo — path, `git init`, purpose README, `claude-sandbox init`, first commit — then one command that launches a session on it |

The skill never launches the session itself. `claude-sandbox` has no detached mode yet, so a
session started under the agent's terminal would die with it; the command runs in yours and
you are attached from the start.

External dependency on the `claude-sandbox` tool, soft in practice: without it the repo is
still created and committed, and the command is a plain `claude` launch, as the skill says.
Soft dependency on `kit-dev`: name a claude-templates template as the goal and, when its
`new-project-from-template` skill is in the session, the skill scaffolds from it; without it
the skill gives the install command and carries on with a bare repo.
`new-project-from-template` points back here for a bare repo. Soft dependency on `sandbox`:
its skill troubleshoots an `init` or a launch that fails. Soft dependency on `dev-flow`: the
launched session uses its `foundation` skill for a thread that needs requirements and
architecture before code, and its `investigate` skill for the first investigation, when
installed, and investigates directly and says so without them. Soft dependency on
`operator-interaction`: the skill writes `.gitignore` lines only for what it creates and, by
judgment, for files no tool creates (claude-sandbox's `init` keeps the `.claude-sandbox/`
lines, a template its own), and the one question it may ask, about a file that could hold a
secret or that you may want tracked, follows its `decisions` skill when loaded; without it, a
plain question.

### operator-interaction

The agent–operator interface: how your agents put what they need from you in front of you so
you can act on it where it appears. It starts with decisions, the most consequential thing an
agent asks of its operator, and with plain names for everything an agent mentions to you.

| Skill | Description |
|---|---|
| `decisions` | Put a decision to the operator so they can understand and answer it where it is shown — a content floor every decision carries, its impact shown in every view, a list line / card / block that scales with the stakes and with how far the operator is from the work, a set order, natural-language replies with an echo, and "decide later" with a wake |
| `plain-names` | Name what an agent mentions to the operator — work items, tickets, branches, investigation series, commits — in plain words, with the id at most as a trailing tag (*the flaky upload test (7c2a)*); a tracker's stored short display name is used as given |
| `decision-page` | Put a set of decisions to the operator as an answer page — a published page of `decisions` cards (short names, decision slugs with popups, flat essentials and folds, each part a click from more and full detail), one radio group per decision for its options and follow-ups, saved on click with no submit — then read the answers back and hand them to the caller, echoed before anything acts on them; a template plus a data file, with a tick-box doc or the plain decisions block as fallbacks |

No skill carries hooks or settings, and the plugin keeps no state of its own. `decisions` and
`plain-names` are knowledge only. `decisions` loads when an
agent is about to ask you to decide, choose, approve or confirm something; `plain-names` when
an agent writes text you will read, or when a skill that writes to you loads it (the
`decisions` floor does). Either loads explicitly with `/operator-interaction:decisions` or
`/operator-interaction:plain-names`. `decision-page` loads when an agent has several decisions
for you and you want to answer them on a page (`/operator-interaction:decision-page`); a set
of review or audit findings goes to chat by default, and the page, which shows each finding with
its code, is offered for it too. The page
publishes with the Artifact tool and the artifact's `db` capability, so your answers
live in that artifact's database, writable by you alone, read back with ArtifactData; without those it falls back to
a doc with tick boxes, or to the decisions in chat. The caller supplies the decisions and
records the answers. `decisions`' `references/gallery.md` renders every case.
`decisions` and `plain-names` each list what you have ruled, with the alternative not taken
— `decisions` in its `references/rulings.md`, `plain-names` in its SKILL.md's `## Rulings`: `decisions` names
what is still provisional (paging a large cold re-show) and marks the parts of its rulings
that were designs made in review, and `plain-names` marks the two calls that were not yours
(one delegated, one made in review).
The plugin names no other plugin and needs nothing else here (`decision-page` needs
claude.ai Artifacts, outside this marketplace, and degrades without them; its pre-publish
check runs under node when present, and is done by reading without it); skills that raise decisions or
write to you can adopt it.

### ownership

Each repo's ownership claim. A `CLAIM.md` at a repo's root states what the repo owns, what
next to it is not ours and whose it is, and, for each boundary with a neighbour, which side
defines it; the other side points to it rather than copying it. A five-line `## Ownership`
section in the repo's CLAUDE.md tells agents when to read it: before filing or forwarding
work that may belong elsewhere, before changing what another repo reads, when a peer says
something is ours or theirs, at a plan's scoping gate, and before starting something next to
another repo's area. A claim declares; it enforces nothing, and each repo writes only its own.
Substance changes come to you for approval first; upkeep lands and is reported.

| Skill | Description |
|---|---|
| `claim-md` | Write, check and answer from a repo's CLAIM.md — the approved shape, a read-only claim check across your repos, and who-owns-what answers that cite the claim |

Soft dependencies, each optional. With `work-items`, a claim change is filed as a work item
with its decision, and the check's fix items are filed too; without it the change is put to
you in chat and the fixes are listed. With `kit-dev`, a split not yet made goes to its
`factor-analysis`; without it the splitting rule is applied in the session. Either way the
split is proposed to you, and agreed, before any claim is drafted. With `dev-flow`, a librarian session lands a claim change through its
cycle; the check compares the librarian section's `Not owned:` lines with `## Not ours` by
name whenever a repo's files hold both, and the `Systems:` lines across repos for a system
two repos list, one given away elsewhere, or a `Not owned:` thing its owner does not list;
it keys on the lines in the files, so nothing is lost without the plugin. With
`operator-interaction`, the approval is put to you per its `decisions` skill; without it, a
plain lettered question.

No hooks, settings, agents or state. The script reads and never writes.

### gpu-sharing

Several agent sessions share one GPU host without handing the card over by chat. Each runs
one stdlib script, `gpu_share.py`, on the GPU host: a state file there, written by atomic
rename and guarded by a lock file that is never replaced, holds the shared and exclusive
holds (each with a VRAM budget, an expected end and a lease) and a strict-order queue in
which an exclusive request blocks new shared ones. Waits poll the state with a timeout and
a total bound and end with the operator; one entry per holder keeps the queue free of
deadlock. Every grant checks a VRAM reading: memory no hold accounts for is counted from
each reading (by process ancestry when the script runs in the host's PID namespace, all of
it above the idle floor when it cannot see the processes), so no leak state is kept. A
hold carries the PIDs of its job (`attach`, or `run`, which acquires, runs a command,
attaches it and releases on any exit), and is reclaimed only on proof that they are dead,
across PID namespaces from the host's. Overtime is shown, never acted on; `break` and a
pidfd-checked `kill` of a recorded PID run only on the operator's word. A release watches the
hold's memory leave the card and reports when it does not (report only); `--clean` asks for
an exclusive slot on a card at its idle floor; a read-only `inspect` shows what is loaded,
whose it is and whether the card is idle, never as a grant. A session on another machine
streams the script to the host over ssh, keeps a job's outputs under the host's state dir
and fetches them as a tar; host-side recipes cover service units, a runner across a series,
an unattended watcher and a server launcher.

| Skill | Description |
|---|---|
| `gpu-sharing` | Request, wait for, renew and release shared or exclusive GPU slots with VRAM budgets and bounded waits, on the GPU host; run a job under a hold that is released on any exit; see what is loaded and whether the card is idle (`inspect`); `init` makes the state dir once; from another machine over ssh, with outputs fetched as a tar |

External, soft: `nvidia-smi`, the default reading command (any command printing used and
total MiB can replace it); without a reading the host config may turn measurement off, and
each grant then says it was unmeasured. External, optional: `ssh`, for a session whose GPU
host is another machine. No hooks, settings or agents; its only state is the state dir on
the GPU host, made by `init`.

Tests: `cd plugins/gpu-sharing/skills/gpu-sharing/scripts && python3 -m unittest discover -s tests -q`.

### chat

Skills for LLM chat sessions in web UIs. Family home under review.

| Skill | Description |
|---|---|
| `product-research` | Structured, goal-driven product research — requirements, web search, candidate analysis, comparison writeup |

## Setup

### Add the marketplace

```bash
/plugin marketplace add https://github.com/kmacmcfarlane/claude-plugins.git
```

Or in `.claude/settings.json` (`~/.claude/settings.json` for user scope):

```json
{
  "extraKnownMarketplaces": {
    "kmacmcfarlane": {
      "source": {
        "source": "git",
        "url": "https://github.com/kmacmcfarlane/claude-plugins.git"
      },
      "autoUpdate": true
    }
  },
  "enabledPlugins": {
    "statusline@kmacmcfarlane": true,
    "statusline-hub@kmacmcfarlane": true
  }
}
```

List `statusline-hub` beside `statusline`: the footer draws only through it, and enabling
`statusline` from a settings file is not known to enable its dependency too. Auto-install from
`enabledPlugins` is unverified; the reliable path is still the explicit
`/plugin install statusline@kmacmcfarlane` below.

### Install plugins

```bash
/plugin install context-guard@kmacmcfarlane
/plugin install statusline@kmacmcfarlane
```

Installing `statusline` installs `statusline-hub` with it. Start a new session: the hub puts
itself in the status-line slot and says so (in the first session, or the second when the
footer had not registered yet), and the footer shows from the session after that.
`/install-statusline-hub` (or `/install-statusline`, which hands off to it) is only for
another scope, removal, or replacing a status line another tool set.

Upgrading from a `statusline` that predates the hub: `/plugin update` does not install a
new dependency, so run `/plugin install statusline@kmacmcfarlane` again (the footer says so
at session start when the hub is missing).

To keep this marketplace itself up to date automatically, see "Keep it updated" in the
`install-statusline` skill.

Or browse: `/plugin` → Discover tab. Install the plugins whose aims match your problems — the
catalog above is the index; nothing here requires anything else here, except a declared
(hard) dependency, which installs with it.

### wi in your own shell

`wi` is not on your shell's `PATH` by default. To get a `wi` command there, once:

- in a Claude Code session with `work-items` installed, ask for "the wi launcher in my
  shell";
- or, from a checkout of this repo,
  `python3 plugins/work-items/skills/work-items/scripts/wi.py install-launcher`.

It writes `~/.local/bin/wi`, which must be on your `PATH` (it says so when it is not, and
never edits a shell startup file). Remove it with `rm ~/.local/bin/wi`. It keeps working
after plugin updates; after an uninstall it exits 127 with its install hint until removed.

## Upgrading: research moved out of dev-flow

The research skills and their agents left `dev-flow` for a plugin of their own, `research`
(operator decision 367 (a), 2026-10-29). After a `dev-flow` update they are gone from the
session until `research` is installed. Per machine, once:

1. `/plugin marketplace update kmacmcfarlane`, so the new plugin is visible.
2. `/plugin install research@kmacmcfarlane`.
3. Restart the session.

- **Invocations.** `/dev-flow:research` is now `/research:research`, and likewise
  `/research:research-deep`, `/research:research-refine`, `/research:research-prune` and
  `/research:chain-of-verification`. Agent types `dev-flow:research-lane`,
  `dev-flow:research-lane-deep` and `dev-flow:research-verifier` are now
  `research:research-lane`, `research:research-lane-deep` and `research:research-verifier`.
  The old names are not kept: typing one finds no command.
- **What carries over.** Run records, knowledge bases, `KB.md` charters and work items need
  no change. Dispatch lines already recorded keep the old prefix, and `usage-report` reads
  the role, not the prefix. No plugin data dir moves: the family keeps none.
- **Without it.** `deep-investigation` writes its strategy doc and stops before the first
  lane, saying so with the install line once; it resumes from the strategy doc after the
  install. `foundation` looks its discovery spikes and a phase's facts up in-session, says
  research was not run and hints once.

## Migrating from `claude-kit`

The `claude-kit` plugin is gone from the marketplace. Per machine, once:

1. **Refresh the marketplace** so the new plugin list is visible:
   `/plugin marketplace update kmacmcfarlane`.
2. **Install what that machine actually needs** (`/plugin install <name>@kmacmcfarlane`) —
   the primary dev machine typically takes all of them; a work machine may want only
   `context-guard`, plus `dev-flow` / `work-items` if you use the plan-first flow; an
   inference box wants expertise packs rather than these.
3. **Uninstall `claude-kit` in the same `/plugin` sitting, before the first session**:
   `/plugin uninstall claude-kit@kmacmcfarlane`. Its hooks and `context-guard`'s (and
   `sandbox`'s) would otherwise all fire in that session — two gates, two relays, two
   guards. It no longer exists in the marketplace, so removing it also stops the duplicate
   skills showing up.
4. **Take over the status line:** install `statusline` (it brings `statusline-hub`) and
   start a session or two. Once the footer has registered with the hub, the hub's
   SessionStart recognises an entry that points into `plugins/data/claude-kit-*/` or
   `plugins/data/context-guard-*/` by its path (no marker needed), repoints it at the hub,
   and says `took over the status line slot in PATH`. Verify the gauge renders in the next
   session. (`/install-statusline-hub --replace` does it by hand.)
5. **Expertise packs** (`goa`, `playwright`, `musubi-tuner`, `ai-scripts`) live in their own
   marketplace: add it with `claude plugin marketplace add kmacmcfarlane/claude-expertise`,
   then install the packs that machine needs (`/plugin install <name>@kmac-expertise`).

Nothing else needs doing: hook state stays where it was (`~/.claude/claude-kit/`), and `wi`
stores inside your repos are path-stable.

## Structure

```
claude-plugins/
├── .claude-plugin/
│   └── marketplace.json         # Plugin index (points to ./plugins/)
├── plugins/
│   ├── chat/
│   ├── context-guard/
│   ├── create-repo/
│   ├── dev-flow/
│   ├── gpu-sharing/
│   ├── kit-dev/
│   ├── operator-interaction/
│   ├── ownership/
│   ├── ralph/
│   ├── research/
│   ├── sandbox/
│   ├── statusline/
│   ├── statusline-hub/
│   └── work-items/
├── CLAUDE.md                    # Placement rules for contributors and agents
├── LICENSE                      # GPL-3.0
└── README.md                    # This file — doctrine and catalog
```

Plugin internals are deliberately not listed here; the catalog above is the front door, and
per-directory trees go stale. Skills are authored in place under
`plugins/<plugin>/skills/<skill>/`.

## License

This project is licensed under the [GPL-3.0](LICENSE).

Copyright (C) 2026 Kyle McFarlane
