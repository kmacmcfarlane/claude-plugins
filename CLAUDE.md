# claude-plugins

Claude Code plugin marketplace. **The doctrine — the seven principles every plugin is
measured against, plus naming practices and the catalog — lives in [README.md](README.md).**
Read it before adding or moving anything. This file carries only the mechanics: where files
go, and what may never be committed.

Do not restate the principles here; restated rules drift.

## Claude Code source material

This repo is public. Read this before you write, commit, push or post anything that touches
Claude Code's behaviour.

1. **Never commit Claude Code's source.** From any copy of Claude Code's source, leaked or
   installed (the bundle or binary included), none of the following goes into any tracked
   file, test fixture, commit message, work-item text pushed with the repo, or issue or PR
   text:
   - verbatim code, or internal strings: message or error text, and flag and event names,
     that the source holds and that are not externally observable. Text that is externally
     observable is not internal; rule 2 says what that is and how to label it;
   - minified or internal identifiers (short mangled function names, internal variable and
     constant names), including as a label in a comment that maps our code to theirs;
   - extraction recipes, such as a grep of the bundle, a byte offset, or an anchor to
     search for.

   Verbatim prompt, system-prompt and system-reminder text is forbidden whatever its
   source, observable or not, the text in your own context included: seeing it in your own
   context is not external observation. Claude Code's own tool descriptions, built-in agent
   and command instructions, and the text a built-in slash command expands to count as
   prompts.
2. **State behaviour as observed or documented.** Observed: say how it was observed (a
   status-line payload, a transcript, a hook's environment, a test run) and on which Claude
   Code version. Documented: give the public URL. Never write "read from the binary", or
   any other internals, as a source. Text and values that are externally observable may be
   quoted or written. Externally observable means observable from outside Claude Code's
   source: shown to users, written to transcripts, passed to hooks in their input or
   environment, in status-line payloads, in API responses, or on a public doc page.
   Inspecting the running program's code or memory (a debugger, a heap dump, an injected
   script) is reading the source, not observing it. Externally observable text covers
   message and error text as well as short machine values the code must match (an error
   code, a field or env-var name). Each is labelled with how and on which Claude Code
   version it was observed, or with the public doc URL. Prompts, verbatim code, minified or
   internal identifiers and extraction recipes stay banned (rule 1), and an unreleased
   feature is not described (rule 4), even where one shows up in one of those places, such
   as a stack trace a user sees.
3. **A fact only the internals show is not written down.** In its place you may leave a
   hint that it can be derived from Claude Code's internals, so agents know to consult the
   source themselves. The hint's topic is a behaviour a user can see, such as when a
   warning fires, never an internal mechanism, component or feature, and it is named in
   plain words only: no location, identifier, value, file or search anchor, and the hint
   does not quote the text, even where rule 2 lets it be quoted elsewhere. For example,
   "when this warning fires can be derived from Claude Code's internals" is a hint; naming
   the function that decides it, or its threshold, is not. No hint is left about an
   unreleased feature.
4. **Never describe an unreleased feature.** Unreleased means not in the public docs and
   not observable in normal use on a public release. A feature that is present but switched
   off is unreleased. When unsure, treat it as unreleased.
5. **Check before every commit, every push, and every issue or PR text you post.** The
   check has three parts, and the grep only surfaces candidates: whether a line is observed
   or internal is decided by reading it.
   - **Shape greps.** `cc_scan` below prints every line holding one of the five phrases
     `bundle`, `binary`, `cli.js`, `minified`, `deobfusc`; a name of one to four
     characters called like a function; a short mixed-case or dollar-bearing token (the
     shape minified names take), the commonest of those only next to a provenance word; a
     version number, since a version paired with a claim about behaviour is to be read,
     not auto-removed; or a `CLAUDE_CODE_` env-var name, to confirm it is user-visible.
   - **The deny-list.** `$(git rev-parse --git-common-dir)/info/claude-code-denylist` is a
     local file, never committed or pushed: one exact internal string or name per line.
     When you meet one, add it there. `cc_scan` greps for every entry, and says so on
     stderr when the file is missing, holds no entries, or cannot be found (outside a
     repo): a scan without it is not clean.
   - **Reading.** Read the whole diff, the message and the post text yourself. It stays
     required whatever the greps print.

   ```bash
   cc_scan() {  # bash; text on stdin; prints candidate lines to read, nothing when clean
     local t gd deny=; t=$(cat)
     if gd=$(git rev-parse --git-common-dir 2>/dev/null); then
       deny="$gd/info/claude-code-denylist"
     else
       echo "cc_scan: not in a git repo; deny-list not consulted" >&2
     fi
     {
       printf '%s\n' "$t" | grep -niE 'bundle|binary|cli\.js|minified|deobfusc'
       printf '%s\n' "$t" | grep -nE '(^|[^A-Za-z0-9_.])[A-Za-z_][A-Za-z0-9$_]{0,3}\(|[0-9]+\.[0-9]+\.[0-9]+|CLAUDE_CODE_[A-Z0-9_]+'
       printf '%s\n' "$t" | grep -nE '(^|[^A-Za-z0-9_$])([A-Za-z]+\$[A-Za-z0-9]*|[A-Za-z0-9]?[a-z][A-Z][A-Za-z0-9]?|[A-Za-z][0-9][A-Za-z][A-Za-z0-9]?)([^A-Za-z0-9_$]|$)'
       printf '%s\n' "$t" | grep -nE '(^|[^A-Za-z0-9_$])([A-Z]{2}[a-z][A-Za-z0-9]?|[A-Z][a-z][A-Z][A-Za-z0-9]?)([^A-Za-z0-9_$]|$)' \
         | grep -iE '\b(via|per|cop(y|ies|ied)|mirrors?|match(es)?|source|internal|chunk|derived|read from)\b'
       if [ -n "$deny" ] && grep -q '[^[:space:]]' "$deny" 2>/dev/null; then
         printf '%s\n' "$t" | grep -nF -f <(grep -v '^[[:space:]]*$' "$deny")
       elif [ -n "$deny" ]; then
         echo "cc_scan: deny-list missing or empty: $deny" >&2
       fi
     } | sort -t: -k1,1n -u
   }
   # before a commit: the staged lines and the message text
   # (MSG=$(cat <-F file>), or MSG set to the -m string)
   [ -n "$MSG" ] || echo "cc_scan: MSG is empty; the commit message was not scanned" >&2
   { git diff --cached -U0 | grep '^+'; printf '%s\n' "$MSG"; } | cc_scan
   # before a push: every commit of the ref you push (<ref>, e.g. main) not yet on any
   # remote, merge resolutions included
   git log -p --cc <ref> --not --remotes | cc_scan
   # before posting an issue or PR: the text itself
   cc_scan < body.md
   ```

   Every hit that is verbatim material rule 1 bans, an internal identifier, a recipe, an
   internal source or an unreleased feature is removed before the commit, never after. A
   hit in prose that only names the rule, as this section does, may stay. Found while it is
   still only on its own unmerged branch: rebuild that branch the way
   `plugins/dev-flow/skills/dev-cycle/references/fix-loop.md` § A leaked secret does (its
   step 1 reach check first, then a soft reset to the merge base and one clean recommit),
   never a fix commit on top. Found once it is merged into another branch (local main
   included) or pushed: stop and hand it to the operator. Scrubbing that history is the
   operator's path, tracked as work item `history-scrub-purge-claude-code-bundle-d-4151`.
6. **Why:** distributing verbatim code or prompts is copyright infringement; observed
   behaviour is fact, and fact is ours to write down.

## Repository Layout

```
plugins/
  chat/                # Skills for LLM chat sessions in web UIs
    skills/
      product-research/
  context-guard/       # Surviving the context window (hook-owning)
    hooks/             # Gate, ledger, rehydrate, gauge.json publish, spin_off.py (the spin-off writer CLI, not a hook) + hooks.json + unit tests
    skills/
      {checkpoint,usage-report}/
      checkpoint/scripts/  # context_forensics.py (where a session's context went, from its transcript)
      usage-report/scripts/  # usage_report.py + item_spend.py (an item's share of the weekly quota by agent id) + prices.json (the weight table)
  create-repo/         # Start a new repo for a thread of work, with a session launched on it
    skills/
      create-repo/     # references/{launch-command,gitignore}.md
  dev-flow/            # Plan before you code; deep research fan-outs; the librarian that takes custody of a repo
    agents/            # scribe, scout, implementer, implementer-critical, implementer-deep, planner, planner-deep, reviewer, reviewer-light, cross-checker, cross-checker-deep (the dev cycle's role workers)
    skills/
      {investigate,implement,dev-cycle,foundation,deep-investigation,librarian-mode}/
      deep-investigation/references/research-peer.md  # finding the research plugin (install record, then cache; never the working checkout) and the run without it
      librarian-mode/scripts/  # quota_budget.py (the librarian's quota sense) + unit tests
    tests/             # test_agents.py: every role agent file's model and effort pin, and its frontmatter shape; test_deep_investigation.py: deep-investigation's research-family security parity, its no-dialog rule, Step 1's research-plugin lookup, Step 4's stop without it and no `dev-flow:research-` agent type left; test_research_peer.py: deep-investigation's research-plugin lookup, run (install record, then cache only when the record cannot answer; no checkout, even one named kmacmcfarlane, ever supplies it, nor a planted `-/` dir; an incomplete root passed over); test_lookup_runs.py: dev-cycle's bindings.md lookups of `wi` and create-skill, run (install record, then cache only when the record cannot answer; an absolute hit only; a checkout disguised as the kit, a planted `-/` dir, a relative installPath or config dir, and another project's cached install never answer; the pre-fix lines spliced back in fail each), and deep-investigation's stored `wi:` and `item_file:` lines never run or written; test_research_parity.py: dev-flow's homes and pointers held to the research family wherever it sits (the stop rule's home, the store lookup copy, scout's pin and tools, every § anchor into the research skill, deep-investigation's ask pointer and sheet check, the files its lookup needs and its fallback lane model, and its key-learnings fallback copy (count range, grade words, the `— changes:` clause) against run-record.md § Key learnings and check-synthesis.py, proved by a mutant), skipped when the family is absent; test_frontmatter_parity.py: the review checklist's frontmatter key copy against kit-dev's house rule; test_decision_tags.py: the librarian's two-word decision tags, their order, the retired spellings and no residue of them; test_impact_line.py: the librarian's stored impact: line, its Effect across the options, and the ⚠ undo: marker stored only on a one-way or costly option, and the tag size and Groom row showing the recommended option's effect, its letter first; test_headline_label.py: a decision raised from one labelled item stores its label and short name first in the headline; test_stop_rule.py: the stop rule's copy in the review brief against its home in the agent brief, and no other copy left in dev-flow; test_long_running_work.py: the long-running-work rule's one home in dev-cycle's references (a wait fires on every exit, on the process and never only a success marker: the PID polled, the exit code from the EXIT line, a dead PID with none reported as killed, a harness notice covering only a job in its command's foreground; the exit status and log tail either way; a detached chain's `set -euo pipefail`, EXIT trap and signal traps; `bash -n`; never editing a running script; a bounded wait with a heartbeat and one concrete watcher; no self-matching `pgrep -f` or `pkill -f`), the agent and review briefs' paste sections, the pointers, each in its section, from the Land step, the librarian's troubleshooting, implement's Step 7 and its worktree orchestration's Dispatch, no copy left in dev-flow and none in an agent body, each check proved by a mutant; test_store_records.py: the librarian's store on card records: the raise and revise commands, machine lines with no new record, the record checker and its disclosure, the headline-only fallback, the reader rule, the missing-file and older-wi rules, the never-upgraded cases; test_answer_lines.py: the librarian's answer lines hold final answers only, a reframe's two lines, and a page publish's counted `shown` lines; test_group_depends.py: the librarian's group and depends lines (who writes them, at raise, reframe, rename and regroup, the id never shown), lazy back-fill in its own store only, the `writer-run:` line, the answer page's writers (layer and dep from the store, refs and open targets, the records stored with `$WI raise`) and the counter's group-id sentence; test_counter_text.py: the librarian's decision numbers from `$WI raise` and `$WI counter`, never a grep or a hand-numbered line (Rehydrate's line, report.md § The counter, decisions.md, Intake step 3, the foundation item's gate decisions), and the older-wi fallback in each; test_resume_scope.py: dev-cycle's resume reduction reads LANDED, PHASE, FRESH's last verdict, ROUNDS, RETRIES and VARIANT from the current pair (a `target:` line and the lines after it) only, a reducer model driven by resume.md's text over fixture records (the two-pair fixtures reduce to S1, or to the retry, variant and round states their clause decides; one pair or none as before), and GATE's state-scoped arm, LIVE's generation and MERGED read from the current pair too (fixtures ix-xii: a decision before a lone `target:` line still PENDING, by the whole-record clause, a fresh foundation pair after an answered gate GATE NONE, a fresh `full` pair after a plan's `CLEAR` computing no MERGED, a fresh pair's generation its own ids alone), S1's parenthetical, the why paragraph, the mode read from the last `target:` line, PHASE's NONE and RIDERS, Step 0.3 reducing before it writes and no `budget:` in the reduction, each scope clause and text check proved by a mutant; test_no_dollar_budget.py: no dollar budget text in dev-cycle, investigate, librarian-mode and foundation (patterns P1-P8 over a file list, an exactly-once allow-list), the cap pinned from the fourth counted review on, § Never in a brief and its four pointers, the `must-fix:` shape and the continue-the-plan-phase rule, each check proved by a mutant; test_foundation_discovery.py: the foundation skill's discovery phase and gate G0 (Steps 0–6 in order, the spikes through the research skill, quick under an orchestrator unless the brief cites the operator's answer, the degrade, disclosure and one-time hint, an unattended run stopping at G0), G0's checklist and its always-the-operator's row, the `G0 passed` line's build, extend or adopt suffix, `NN_charter.md`, a late discovery's `NN_discovery.md` (never a second `00_initial.md`), G0's probe-as-hold line, § Finding the place's rows and their order, each Place cell held on its own (row 0 for the Frame and its adopt arm, the adopt row after the re-run row, lite rows before full, an older series read as skipped before the discovery row), § Older series' default skip and its line-less block case sent to the Frame's adopt path, a standalone run's foundation line written with `00_initial.md` and never in the Frame, Step 1's full, waived and lite scopes, dev-cycle's briefs, hand-off (at a `CLEAR` or after a carry) and adopt clauses and resume's S7 naming G0, and a section-anchor check that every foundation `references/<file>` § anchor in dev-flow resolves, each check proved by a mutant; test_foundation_items.py: the foundation run on an umbrella item with visible phase items (2db6 F2): dev-cycle's redirect and its arms (only a phase-kind line redirects to the parent), Step 0.3 writing no `target:` line on a foundation record, the loop's rules (the place's step, the same-step keep, a fresh pair after a revise or a closed reopen and where it reads the operator's words, the older pair kept while row 0's adopt path waits, the claim unless yours and never a done item, each phase in its own pair, no pair under `Driver: session`, row 1 ending U's loop, a reopen's record read by § Reopens), the Frame's one decision under its pair, its five parts and its order with U's line last, the cap per pair (no `budget:` line, the `must-fix:` phase word, the Frame counting no review, a carry's home, a count that starts at zero), the session's handoff at a close, gate decisions raised on phase items (reused, a `gate:` rider, store-less in the record), the carry route (the gate decision always raised after a carry, a reported G2 included, never `reported`), resume's gate-scoped GATE arm and its S7 and Group D foundation clauses, record-lines' `gate:` rider and second `target:` writer, the brief's phase item, pair cap and carried Gate cell, the reopen filed once per answer (its key, the deciding answer, written after the add and before the claim, read by the not-filed-again check and rules 2 and 4, an unkeyed open reopen adopted and keyed) and claimed as its own target, (d) offered at a full run's G2 and G3 only (at G1, in lite, or at G2 on architecture alone, a revise), the held gate defined once and named the same in gates.md, moves.md, the brief, R1, R3 and row 1 (never named or marked by the reopen, its marks ignored), one open test for a store-less reopen in row 1, § Reopens and Step 0.2 (its record, or an open serial, with no closed line; a missing record re-opened from the serial), the reopen's rows R1–R4 in order (R3 a store's only) (the reopen serial written with the operator's words, the closed line, U handed back), an in-flight reopen adopted with its R, the gate rider on the run's own record (a reopen's: R's) in SKILL.md, record-lines.md and state.md, the foundation skill's U and its tag-and-ref-only adds at four sites, the fenced phase-item filing block, the Item column and Driver field, the carried gate, row 0's adopt path (a finished older series kept out), its order and its wait, the plan item closed when one exists, the carried findings in the plan's Acceptance and the next phase's brief, a standalone run filing at the Frame's answer, adoption (edges and claims kept, the line before the tag, the done spike, G0 from the record), moves and gates, and librarian-mode's not-factored rule, redirect and not-twice line and the idle turn's waiting umbrella and its fold (a reopen item its own row), each check proved by a mutant; test_foundation_landing.py: the foundation's landings (2db6 F3): dev-cycle's landing step (rows 4, 10, 12 and 13 and a reopen's R2, the Foundation landing variant, worktree and branch `<U>-<step>`, the full brief's landing checks, the one build allowed before G3, never /implement, a deferral opening no pair, the loop ending after a landing under `Driver: session`), the landing pair a build pair (`target: full`, no `budget:` beside it, `must-fix:` `build`, the build cap's end), rule 5's close (the Landed line right after `landed:`, then `$WI done` after the base checks and cleanup, in place of Step 5.5, no claim in it, the close mapping, nothing closed in lite or a reopen, no close at a gate's pass), resume's REMNANT landing branches, S7 (a landing pair lands; G3 read from the place alone) and the landing tail (the Landed line repaired, the current pair's phase item, a done item continuing the loop, rule 5's close), the landing brief and the review brief's landing checks (not in the plan review), the only-writes sentence naming the Landed lines and a carried Gate cell, the Landed list and its three line forms, § Finding the place's landing rows right after their gate rows and what resolves them (a Landed-list line, a merged landing branch, S2, a plan holding `F0`), § Landing (Files in scope with the deferred and carried sets, one Landed line per doc set, `CLAIM.md` with no further decision, its Status and Amendments, the deferral, its item closed before its line, a lite run's deferred docs landed by row 4 after the move, and never the interim repo), a carried finding never held against a landing, `Leave the branch` ending a standalone landing, a run begun before landings landing its charter without writing over a live pair, a moved series' item resolved here before any landing or filing row (store-less, the record re-pointed), row 13 and the adopt path's deferred line only outside the owning repo, an old ADR's Status line in the architecture set's scope, a pair mid-phase kept whatever its ref by one definition, and the landing tail's finished mark the landing's worktree and branch, a series moved before G3 adding U (tag, ref, carried-from note) and leaving its phase items to row 0's adopt path, a fresh revise or closed-reopen pair with no dispatch mid-phase and the revise words read from the last same-ref pair with a `gate:` rider, U's handoff naming the slug dispatch while deferred lines remain, and S7's gate step scoped to a phase pair, R2 in order and its Landed line alone, the reopen names, the held gate and the fresh pass on return, the closes and the `Driver: session` hand-over (release, then handoff), the lite landing before the filing, the carried lines of an older series, gates G1–G3 and § 3, the Landing map, moves' re-land step, and `F0` named nowhere but § Older series, each check proved by a mutant; test_foundation_manifest.py: the full review of the work items before filing (2db6 F4): the Features table's filing columns (Action, Title, Name, Type, Priority, the header whole), their limits, deps by an earlier row or an existing id and the description built from the row with its test-plan pointer, gate G3's set checks (the filing columns, deps acyclic and earlier, no duplicate of an open item against the store listing the review brief pastes at G3, skipped with no store), the G3 decision showing the item set, the filing of exactly the table's rows from their columns (Title and Name single-quoted, the description on stdin from a quoted heredoc), a change to the set a new serial and a G3 re-run, one definition of the approved table (the Features table as the Supersedes blocks compose it, through the latest serial the G3 decision or its re-run approved) read by step 2, step 5, a filing cut short, foundation Step 5 and a later reopen, one rule for how a row's item is found (its suffix, else a pre-suffix item's title, else reading; an unsettled row reported, not filed) with every reader pointing at it (step 5, a filing cut short, R3 and R4, G3's duplicate exemption, step 2's deps, the review brief), the filing check after it (a gap filed and groomed, a missing dep added, nothing filed twice) before the close, the pointer the filing writes the one the check reads, a filing cut short continuing by row through steps 3–6, an older plan gaining the columns before G3 and a row an older series files late going through step 2's command, from its filing columns when it has them, else with stated defaults (a long Feature cell shortened), a reopen's G3 re-run filing the new rows of the approved table (the latest serial its G3 re-run approved) and grooming them, and naming at its close, filed or not, every revised row `revised, reshape pending` and every removed row `removed, drop pending (item <id>)` (R3, R4, After a later reopen, moves; store-less too, its removed rows with no item id), the Report's pending line, a revised row's own item no duplicate, the G3 listing's open statuses (parked included) with each item's parent and summary, no separate manifest, and the foundation and dev-cycle pointers, each check proved by a mutant; test_foundation_provisional.py: pre-filed features (2db6 F5): the key every reader finds a provisional feature by and the block's Provisional list, parked unasked only in a new repo or when the item names the project (else asked; a `doing` item only on a yes; never re-parked, the key noted instead; the parked-unasked list shown in the Frame decision or the first gate), read as sources (G1), one outcome each at G3 (reshape, replace, drop) in the plan's reconciliation table and checked there, the Action `reshape <id>` its item named by id in the one rule and changed in place with `$WI set` (the description first, from a quoted heredoc, an exit 3 named `reshape needs a hand edit`, one awaiting-a-hand-edit test (a marker with no later done line for its key) applied by every reader, rows 4a and 14a and dev-cycle's loop and close ending the run on U's handoff, written there and at R4 from the test to name every item still awaiting with its exact first paragraph (an exit 3 writes only its marker), the rest run from unpark on after the edit with set desc never re-run, the reconciliation note last; unparked only with the key as its reason, a grooming item's questions kept, never on a done item or an id not in this store), replace and drop each one `done --drop --note`, carried out at filing, in the filing check and a cut-short resume, a reshaped item a hold blocks groomed (a grooming item's questions kept, a hold already there never appended again, a parked one named with its hold), a closed item's row named not run with its status at R4, a `reshape <id>` row's own item no duplicate, only a reopen's own `reshape <its item>` rows reshaped by R3 at a G3 re-run and no longer pending, dev-cycle's phase brief naming them in its `Provisional features:` line, the adopt path and older series, an adopt at G0 leaving them parked, and the Report's Provisional line, each check proved by a mutant
  gpu-sharing/         # Several agent sessions sharing one GPU host: a leased lock, a queue, shared and exclusive slots
    skills/
      gpu-sharing/     # references/protocol.md (the model, sweep, grant pass, readings, soundness, recorded processes, run), references/recovery.md (overtime, stale and unknown holds, the order of recovery), references/integration.md (how a host's tools plug in: the wrapper, service units, a runner across a series, an unattended watcher, a server launcher, the one-lock rule, inspect's probes), references/remote.md (a session on another machine: the ssh stream form, outputs fetched as a tar, tunnels stopped by their saved PID, the host copy), assets/config.example.json
      gpu-sharing/scripts/  # gpu_share.py, run on the GPU host (stdlib) + unit tests: test_engine.py (init, the lock and atomic writes, leases on the boot-time clock, the queue and its order, one entry per holder, readings and U by ancestry, sweep 3, bounded waits, on an injected clock), test_priority.py (strict order across priorities: a later higher-priority ticket first, a lower one that fits held behind a waiting higher head; the behind-N line in status and a timed-out wait counting only strictly higher priorities), test_accounting.py (each hold counted at max(budget, measured use) on a sighted reading and at its budget on a blind one, the charge in status and --json, shrink lowering only and granting in the same command), test_deps.py (dependencies: --after and --after-ok, a dependent holding no place, a failed --after-ok ending its ticket with exit 13 in one sweep, the outcomes recorded at every end and their keep rules, the id rules, one entry per holder relaxed once, the computed format with a format-2 copy locked out only while a dependent waits, the foreign-writer marker under fake fstats, status naming the raising ticket), test_preempt.py (yield and preemption: renew's exits 10 and 11 to the head's blockers, only when the head would then fit by the what-if over charges, never to a higher-priority hold; the unservable flag, preemption ignored past its grace, the cost note on a shared grant), test_seam.py (the command seam: each mutating command's body reading and sleeping nothing and matching the CLI, wait_step and verify_step on an injected /proc view, 16-hex entry ids and their resend rules, cancel, status --id's four cases, the target-uid check, the ticket and hold caps, an older script's 8-hex ids still working), test_backfill.py (backfill at the head's priority: a later same-priority ticket granted past a head waiting for memory when preemptible or ending before the head's expected start, never at a lower priority, past a clean, gated or exclusive-held head, or once the head has waited backfill_stop_min; the head's expected start, 11 to a preemptible backfill only when the head would then fit, the overrun flagged once, and the hold cap named as the head's reason with the yields unchanged), test_concurrency.py (racing acquirers, grant-or-timeout under a release, signals inside a locked section, a real reading command), test_process.py (attach and its records, sweep 2 on proof of death, the NSpid tail across nested PID namespaces, hidepid, attribution through resolved records, overtime, extend, break, on a fake /proc), test_run.py (run and run --detach on real processes: release on any exit and the EXIT line, crash reclaim, run --id never releasing, no fork under the lock, kill's checks and its pidfd signal), test_measure.py (clean-measurement slots, report-only release verification by ancestry, by unaccounted memory and blind, outside the lock), test_inspect.py (inspect: the view, attribution, the verdicts and their evidence, probes with their pid_file, timeout and config-permission rules, the folder rule on every program run (link places, #! interpreters) and on a pid_file, the reading commands' PATH lookup, read-only and lock-free, before init), test_fetch.py (run --tag and fetch: the tar under its tag, symlinks and special files left out, bounds refused before a byte, no lock), test_recipes.py (integration.md's recipes extracted and run: the wrapper, the one-job unit's start, stop and refused start, the series driver and its yield, the watcher's back-off, the server launcher), test_remote.py (remote.md's recipes through fake_ssh.sh, a stand-in that re-parses its words as a remote shell: hostile arguments, run --detach outliving ssh, fetch, tunnels, the host copy, ssh only to the inference host), watcher.sh (the watcher recipe's harness), test_text.py (the rules, the exit table against the script, runs by the plugin root, process safety in commands, the generic scan and the local private-denylist), test_mutants.py (each check proved by a mutant, run in a copy of the plugin)
  kit-dev/             # Maintaining this kit itself
    skills/
      {create-skill,update-kit,new-project-from-template,factor-analysis}/
    tests/             # test_standalone.py: each plugin's suites pass from a copy of that plugin alone; test_description_length.py: every plugin.json and marketplace.json description's summary and whole length capped, the two copies identical, and no degrade prose in its dependency clause, each check proved by a mutant; test_catalog_notes.py: the degrade notes pinned in README catalog cells (dev-flow's and research's operator-interaction entries), proved by a mutant; test_declared_edges.py: every cross-plugin skill, CLI or data-path reference is declared in plugin.json (its name heading an entry of the description's dependency clause) and the catalog; test_fenced_wi.py: no fenced command in plugins/**/*.md runs a bare wi, or greps `^decision [0-9]` for a decision number (the older-wi fallbacks allowed), and the checkpoint skill raises with `$WI raise` and keeps that fallback; test_checkout_lookups.py: context-guard's checkpoint and ralph's backlog-yaml `wi` lookups, run against a checkout or sibling repo disguised as this kit (the installed copy only, never a checkout script), byte-equal to dev-flow's canonical copy, and the checkpoint's mark_checkpoint.py lookup (absolute paths only), each guard proved by a mutant; test_relative_runs.py: every script a skill runs by a path (claim-md, decision-page and its writer brief, the quota sense, the checkpoint's handoff_path.py and spin_off.py, install-statusline-hub, the librarian's record check, gpu-sharing's gpu_share.py) names an absolute base: the SKILL.md's `${CLAUDE_PLUGIN_ROOT}`, or a placeholder (the `<plugin root>` its **Plugin root** line states) taken in a guard that refuses a root that is not absolute, never a path under the working directory; each run from a checkout holding planted same-named scripts, the placeholder unfilled, filled with `plugins/x` and filled with the root, never runs a plant; the unguarded line and the old relative line are the mutants; test_lookup_guard.py: every lookup of another plugin's file (a fenced block that reads the install record, or the launcher) is one template byte for byte from its `P=` line to its bind line, holes aside (the quota sense's `REL=` line the one named variant; the research peer, the checkpoint mark and the `wi` launcher frozen variants), and no command in plugins/**/*.md takes a script or instructions from the checkout (any expansion but `$P`, `$IP` and the config dir before `/plugins`, a relative `plugins/` path, `cd … && ls`, `find -name`/`-path`/`-regex` or `ls` of a script, a relative script run under any interpreter or a relative fallback, an unguarded placeholder run, `${CLAUDE_PLUGIN_ROOT}` in a reference's command; every CommonMark code block and command span), a `"$P"/cache/` glob only after the `P=` line, its safe sites in frozen lists equal to their literals, each check proved by a mutant
  operator-interaction/ # The agent-operator interface, starting with how decisions are raised and shown
    skills/
      decisions/       # references/{worksheet,rendering,replies,evidence-basis,rationale,rulings,gallery,card-record,legacy-cards}.md
      plain-names/     # plain names for what agents mention, the id a trailing tag
      decision-page/   # a set of decisions as an answer page: assets/{index.html,cards.example.json}, references/{cards-schema,writer-digest,writers,fallback}.md, scripts/check_cards.js (the pre-publish check, and --record for one card record; node optional), scripts/upgrade_cards.js (older page data to decision-page/5, rev kept), scripts/split_writers.js (a page's cards split among writers by group and dependency, under the cap)
    tests/             # test_impact.py: the decision page's impact check and renderers (under node), and the decisions gallery's impact at every size; test_chat_context.py: the decisions skill's chat cards and blocks carry a Context section in the page's order, and a ▸ Open questions fold above the Impact (the templates and every gallery card and block); test_act.py: the page's act field and its check (under node), and the gallery's To act on parts, placeholders and labels; test_context.py: the page's context field, its TLDR check and render order, decision references, their tooltip and the reference rule, and the pre-publish runner (under node); test_depth.py: the page's detail levels, the More button's option detail, links and the runner's depth lints (under node); test_shape.py: the page's level shapes and their render, the Impact one facet a line, and the runner's shape, rec-only effect and id lints (under node); test_option_impact.py: the decisions skill's chat cards and blocks carry no card-level Effect, and each option its own effect, reach, undo and cost (the templates and every gallery card and block), and no `$` amount in a gallery round ask's round cost or cost facet nor a dollar in the review-cap example (§ 5), real money elsewhere left alone, each proved by a mutant; test_digest.py: the decision page's writer digest against the schema's fields and their Required cells, the runner's lint keys and line starts, its thresholds and the example's follow list, each check proved by a mutation; test_sticky.py: the decision page's progress bar is sticky (token background, z-index), a child of `.wrap` after the header, with no overflow on its ancestors, each check proved by a mutation; test_none.py: the decision page has no Options in full, and leaves off a part, facet or field that is empty or none through one helper (under node); test_source_labels.py: the plain-names skill's Source labels rule and its ruling, and tracker ids still name first, tag trailing (plain-names and the decisions gallery); test_excerpt.py: the decision page's code block draws an excerpt escaped and unparsed, control characters as U+ tags, and excerptProblem's refusals, each proved by a mutation (under node); test_parity.py: the answer page's parity with the chat card, the *Both surfaces* ruling in both skills, and the page forms of the card rules: the system and mechanism lints and their text (259, 268), bundle groups: the band, the Shared context fold, the check and the runner's reads (263), the label after the title (answer 313), the page shell: the group map, Expand and Collapse all, the rows and their quick answers, no popup left in the text (V1), a group's numbers on its heading (answer 365): the compaction rule (contiguous, gaps, one, unsorted) in Python and on the page, the page's heading and map button for every layer, Other decisions too, escaped, the runner's lint on a layer title ending in numbers, the chat heading form and the doc fallback's, every gallery group heading against its cards, the skills' text and the ruling, and each attachment's place (fa1e): the page's Attached summary against the chat line for the same records, each check proved by a mutation (the runner's and the page's under node); test_record.py: the page's decision-page/5 and decision-card/5 checks, one refusal each, and the runner's --record mode (under node); test_upgrade.py: the upgrader on the legacy and kit fixtures (tests/fixtures/), the name trap and its mutant, every rev kept byte for byte, all or nothing (a bad or duplicate n, a bad option letter), --only and --records on every input (under node); test_answers.py: the page's answer document is exactly its seven fields, and an answer counts only for its card's exact rev (under node); test_legacy.py: the legacy reference's map rows (the stored lines' too) and six reader rules, and no file keeping a clause it moved (the librarian's store files when dev-flow sits beside it); test_finding.py: the Finding after What (F7) on both surfaces: the page's part, its check and escaping, the runner's id, cold-read and mech reads of it, the chat card's Finding line and every gallery card raised from a finding, each check proved by a mutation (the page's and the runner's under node); test_scope.py: the Scope line against the requirements (F8) on both surfaces: the page's part (its level a boxed word), its check (page and record mode) and escaping, the runner's id, cold-read and in-all reads of it, the chat card's Scope line and every gallery card that carries one, each check proved by a mutation (the page's and the runner's under node); test_likelihood.py: the Likelihood and Best response? on a risk decision (F9) on both surfaces: the page's part (its kind a boxed word), its check (page and record mode) and escaping, the runner's id, cold-read and in-all reads of it and its likelihood and best lints, the chat card's Likelihood and Best response? lines and every gallery risk card (a fact with its source or the evidence and what would settle it; never no data, an estimate or an unsourced percentage), each check proved by a mutation (the page's and the runner's under node); test_rejected.py: the Rejected alternatives fold (F2) on both surfaces: the page's last bottom fold (its summary the count and the titles; each title bold, its reasons as bullets), its check (page and record mode) and escaping, the runner's id, cold-read and in-all reads of it, the upgrader's map of the kit's shape and its refusal of any other, the chat card's closed line and a block's open fold, last, in the templates and the gallery, each check proved by a mutation (the page's, the runner's and the upgrader's under node); test_pros_cons.py: each option's Pros and Cons inline and labelled on both surfaces: the page's rows, their check, *if chosen:* and the runner's tradeoffs lint (under node), the chat card's `*pros:*` and `*cons:*` lines (the template and every gallery card), each check proved by a mutation; test_option_view.py: an option's view on both surfaces in the order Plan in brief, the Pros | Cons table, then the facets: the page's view, picking that opens one and closes the other, More toggling one, check()'s plan refusal and the runner's plan lint (under node), the chat `tell me (x)` answer and each block's views under its Impact table (the templates and the gallery), each check proved by a mutation; test_items.py: the What part after Context on both surfaces: the page's render (What · N items, each item and its per, escaped, never folded), check()'s what and items refusals, the runner's set refusal (a count where the card says what is decided, with no items or too few, a lint on a card the upgrader carried over; page and record mode, never the page's own check), the count lint's items fix, the rec-only lint on per and the id lint over the What part (under node), the chat card's **What:** line and item bullets (the templates and the gallery), each check proved by a mutation; test_handover.py: what the page hands its caller: a follow-up as `kind: follow-up`, one showing per new card with its `rev` and their count, and the tick-box headings' `(rev …)`; test_attach.py: the Attached fold (F3) on both surfaces: the page's second bottom fold, each attachment closed, its body by its kind's shape, every text escaped, the [[att:id|label]] link and openAtt, check()'s refusals, the runner's link and secret refusals and the skill's grep step on its patterns, the id lint, cold read, size lint and card-in-all, the upgrader's map, the chat fold line and open form, each attachment with where it is (fa1e: the page's summary and heads, escaped, the chat summary and heads, the runner's unattached lint, the cold read), and one kind list everywhere, each check proved by a mutation (under node); test_layout.py: the page card in the v5 order (TLDR; the dependency line; Context, What, Finding, Scope, Likelihood; the Open questions and Assumptions folds; the Impact; the round lines; the options with their lines, Pros and Cons rows and More, the follow-ups, the words; Clear answer; the Background, Attached and Rejected alternatives folds, no Dependencies fold), and the dependency line (03ab F3): after the TLDR, none for a none dep, an on-page target `N (name)` a link that opens its card, a ref its slug, escaped, dep refused unless one line, an older detail.dep linted key, each check proved by a mutation (under node); test_links.py: stored groups and dependencies in chat (03ab F3): the dependency line's form, second after the TLDR, in the template and the gallery's dependent card (its target a card in the same section), the SKILL.md clauses, a stored group the group, no group id shown, the plain-names sentence, no Dependencies fold left in the skills, and the rulings bullet; and the dependency-tree order inside a group (03ab F7): its rule in the decisions skill, rendering § Order and its open-target sentence, the rulings bullet, the gallery's worked order (example 38), and the runner's deporder lint on fixtures (under node), each check proved by a mutation; test_writers.py: the answer page's card writers (03ab F4, F5): split_writers.js on fixtures (one writer for the example, whole layers, a dep across layers, the transitive closure, a layer over the cap cut but never its chain, a chain over the cap marked, an open target reported, a ref clean, a malformed skeleton, Other decisions last, the cap against writers.md; under node), writers.md's split, brief and merge, its store-agnostic text, the SKILL.md, digest and schema pointers, and the runner's group-id lint, each check proved by a mutation
  ownership/           # Each repo's ownership claim (CLAIM.md): what it owns, what is not ours, its boundaries
    skills/
      claim-md/        # references/{format,checks,answer,estate,example}.md, assets/CLAIM.template.md
      claim-md/scripts/  # claim_check.py (the read-only claim check) + unit tests; tests/test_write_steps.py: write mode proposes and agrees the split before any draft, never writes a draft into another repo, and its upkeep skip names the approve step; estate.md's hand-over checks the approved text and a draft for another repo is always asked, upkeep included; each rule proved by a mutant
  ralph/               # Unattended agent loops over a backlog
    skills/
      {backlog-yaml,backlog-entry,backlog-grooming}/
  research/            # Research into sourced, verified findings or a knowledge base; chain-of-verification; a repo's RESEARCH.md
    agents/            # research-lane, research-lane-deep, research-verifier (the research family's workers)
    skills/
      {research,research-deep,research-refine,research-prune,chain-of-verification}/
      research/scripts/  # tool-preflight.sh (Step 5.1 tool check), scan-findings.py (the scan floor under the verifier), check-sheet.py (the verifier's sheet against its own table), check-synthesis.py (the synthesis's Key learnings section, by shape) + unit tests
      research/assets/   # RESEARCH.template.md (the repo-root map of a repo's research corpus)
    tests/             # test_research_agents.py: the research workers' pins, frontmatter, § Profiles rows, lane variants, docs and no `dev-flow:research-` agent type left; test_research_asks.py: the family's asks as text, the owner section, its pointers, the ledger kinds and the manifest edge; test_research_stop_rule.py: the three agents' stop-rule copies against `research-lane.md`, the family's home; test_research_verifier.py: the verifier's procedure rules, its sheet template against check-sheet.py, and the research skill's run of the check; test_quota_lookup.py: the quota-sense lookup, run (install record, then cache; no checkout, even one named kmacmcfarlane, ever supplies the script); test_store_lookup_run.py: the `wi` and quota-sense lookups, run against a checkout disguised as the kit (install record, then the cache only when the record cannot answer; a hit only when absolute), and a resumed run's brief (a stored `wi:` line never run, a stored `item_file:` never written to, the item rebuilt from the store and a plain, existing, non-symlink id inside the checkout, a rejected id never named again), and a refine run's prior item filtered before its `--ref`, each guard proved by a mutant; test_research_md.py: the RESEARCH.md template, its owner section (the four content sources, the exact pointer line, CLAUDE.md never written, no `@` import), rule 3's order, the skills' pointers and the docs naming it; test_key_learnings.py: the Key learnings section (after the answer, 3–7 graded items, what each changes) in the synthesis order, the quick answer form and the KB promote step, the report's KEY LEARNINGS field with no KEY FINDINGS left, and the synthesis check's run and rules against check-synthesis.py, each check proved by a mutant
  sandbox/             # Isolated execution: claude-sandbox + the checkout/worktree convention (hook-owning)
    hooks/             # Checkout guard (its predicate shared; --status asks it from a shell), checkout_notice.py (SessionStart + SubagentStart: the guard announced up front, silent when off) + hooks.json + unit tests (test_checkout_guard.py; test_checkout_notice.py: the notice's text, silence, budget, escaping, status sentence and parity with the guard, each check proved by a mutant; test_checkout_status.py: the --status lines, its parity with the hook and the notice, and SKILL.md's frozen codes, each check proved by a mutant)
    skills/
      sandbox/         # references/checkout-guard-rules.md (the checkout guard's path rules)
  statusline/          # Always-on status line footer, a statusline-hub display hook (hook-owning; hard-depends on statusline-hub)
    settings.json      # plugin settings default: subagentStatusLine (agent-panel rows)
    hooks/             # statusline (renderer), subagent_statusline (agent-panel renderer), sensor, session_start (registers the hub hook, prune) + hooks.json + unit tests
    skills/
      install-statusline/  # coworker install, hands the slot to install-statusline-hub; references/sensor-contract.md
  statusline-hub/      # The status-line slot, shared: owner-mode dispatcher + embed-mode tee + consent-only wrap mode (hook-owning; owns the statusLine entry)
    hooks/             # hub (render), registry (hooks.d, segments/), tee, owner, session_start (install, takeover, heal, refusal notice), housekeeping (prune) + hooks.json + unit tests
    skills/
      statusline-hub/  # embed recipes (ccstatusline, Starship, shell wrapper), references/hook-contract.md
      install-statusline-hub/  # installer script (install, remove, replace, wrap, unwrap, --status)
      install-statusline-hub/scripts/  # install_hub.py, the installer
  work-items/          # Repo-durable work items + the work-source provider interface
    skills/
      work-items/      # wi CLI (incl. `wi estate`, the cross-repo sweep), references/{format,provider-interface}.md, tests/ (test_links.py: the group and depends lines in `needs-input --json`, `estate --json` and `wi lint`)
      work-items/scripts/  # wi.py, the wi CLI; wi, its shell launcher (copied to ~/.local/bin by wi install-launcher, on request)
      work-review/     # the on-demand cross-repo review, written from `wi estate`
```

Every plugin carries `.claude-plugin/plugin.json`; a skill directory holds `SKILL.md` plus
optional `references/`, `scripts/`, `assets/`.

## Conventions

- **Skill location**: `plugins/<plugin>/skills/<name>/SKILL.md` (never `.claude/skills/`).
- **Agent location**: `plugins/<plugin>/agents/<name>.md` — auto-loaded by the plugin system.
  Agent `.md` files define role, tools, model and effort. Task-specific context is injected via
  the Agent prompt, not baked into the definition. One role per file and one effort per file: a
  role that needs a second effort gets a second file, and the per-call `model` moves a file
  across models. Two plugins ship agents:
  - `dev-flow` ships eleven role workers for the dev cycle — `scribe`, `scout`,
    `implementer`, `implementer-critical`, `implementer-deep`, `planner`, `planner-deep`,
    `reviewer`, `reviewer-light`, `cross-checker`, `cross-checker-deep` — whose frontmatter
    is `name`, `description`, `model` and `effort` only (`tools` left out: every tool);
  - `research` ships three: `research-lane`, `research-lane-deep` (the same lane at a second
    effort) and `research-verifier`, the workers of its skill family, routed by its
    `research` skill's `references/intensity-and-routing.md` § Profiles.

  Bodies come in three classes: minimal (the role only; the prompt is the brief) on ten of
  dev-flow's eleven; a short read-only evidence contract on `scout`; and the research trio's
  full contract (file shape, evidence and security rules), in the body so every lane loads it
  by construction. `plugins/dev-flow/tests/test_agents.py` keeps every role file's model and
  effort pin in step with its table, and `plugins/research/tests/test_research_agents.py` the
  research trio's. (The three agents that served the deprecated plan-execution skill were
  retired at Phase 3.)
- **Hook location**: `plugins/<plugin>/hooks/<name>.py` — registered in that plugin's
  `plugins/<plugin>/hooks/hooks.json`, which lists each hook under its event (`PreToolUse`,
  `UserPromptSubmit`, `SessionStart`, `Stop`, …) with a `matcher` and a `command` that names
  the script through the plugin root, `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/<name>.py"` —
  never a relative path, since the command runs with no guaranteed working directory. Tests
  live in `plugins/<plugin>/hooks/tests/` and run with `python3 -m unittest discover -s tests -q`
  from the hooks dir. Hooks, status lines and `settings.json` writes belong only in the
  plugin whose stated aim is that behavior; each such plugin carries its own `hooks.json`
  with only its hooks.
- **Plugin-level tests**: tests not tied to hooks live in `plugins/<plugin>/tests/`, run with
  `python3 -m unittest discover -s tests -q` from the plugin dir.
- **Plugin registry**: `.claude-plugin/marketplace.json` — update when adding or removing a
  plugin (not when adding skills to an existing plugin). Its `name` field, `kmacmcfarlane`,
  is **frozen**: it suffixes every plugin-data directory.
- **Plugin descriptions**: a plugin's `description` is, in order, one summary sentence in
  plain words, about 100 characters, 120 at most; then `(agents: …)` when the plugin ships
  agents (their tests require the names); then the dependency clause, names only (README
  principle 4), each name heading an entry as
  `plugins/kit-dev/tests/test_declared_edges.py` requires, e.g. `(soft: a; b)`,
  `(requires X; soft: …)`. An external entry carries its kind, the same as its catalog
  cell: `external:`, `external, soft:`, `external, required:` or `external, optional:`.
  The plugin.json and marketplace.json descriptions are identical. Why: the plugin menu
  shows the whole description, and a long one overflows it (observed by the operator,
  2026-11-17).
  `plugins/kit-dev/tests/test_description_length.py` caps the summary and the whole.
- **README footer**: a `README.md` inside a skill folder is allowed, for humans, and ends
  with the line `*User-facing documentation, not agent instructions.*` (the dev-cycle
  review checklist lints this).
- **Skill reference paths**: bare relative paths (no `./`, no `${CLAUDE_SKILL_DIR}`).
- **`wi` in skill text**: a fenced command runs the resolved `$WI` (the lookup's printed
  absolute command), never a bare `wi`; `wi <verb>` in prose names the verb. A bare `wi`
  runs the first `wi` on `PATH`: in most sessions there is none, and where a person put one
  there it may be another tool or another install. `plugins/kit-dev/tests/test_fenced_wi.py`
  scans for it (comment lines exempt).
- **Checkout-free lookups**: a lookup never takes a file from the working checkout: another
  plugin's script, or the kit's instructions, comes from the install record, then the cache
  only when the record cannot answer, and only by an absolute path; scripts run by an
  absolute, guarded root (a SKILL.md's `${CLAUDE_PLUGIN_ROOT}`, or a placeholder taken in a
  `case $R in /*)` guard). `plugins/kit-dev/tests/test_lookup_guard.py` holds every lookup
  copy to one template and fails a new checkout path or relative run; each allow-list equals
  its frozen literal, so adding an entry to a list or its frozen literal needs an operator
  ruling, cited in the entry's reason.
- **Cross-skill references**: a skill may point into a sibling skill of the *same* plugin by
  its backticked name right before a bare path — "the `investigate` skill's
  `references/investigation-format.md`".
  Never `../`, never a path into another plugin (there, README principle 4 applies).
- **Catalog upkeep**: any change to the shape of the marketplace updates the README catalog
  in the same commit.
- **Peer hints** (the mechanics of README principle 4's degrade, disclose, hint once; when a
  hint may never show is principle 4's list, not restated here):
  - *Disclosure* is part of the run's result whenever a degraded path changed it: one plain
    clause naming what was skipped ("items not filed: no work-item store tool"). It never
    carries the install command; the hint, when shown, adds it. A run whose result is
    unchanged says nothing.
  - *The hint* is one line, prefixed by the source plugin's name, naming the benefit rather
    than the mechanism: `<source>: <what you got instead>. <peer> adds <what it adds>:
    /plugin install <peer>@<marketplace> (one-time tip; KMACMCFARLANE_NO_PEER_HINTS=1 hides
    these)`. In a sub-agent or under an orchestrator's brief the skill returns only the
    disclosure, and the top-level session that reports to the user may add the hint once.
  - *Hooks* show it once per (source plugin, peer) per install of the source plugin, at most
    one per source plugin per session, and never once the peer is detected. When several
    peers are missing, the one shown is the peer whose absence costs the user most, in the
    source plugin's own order. The hook that shows it is the one that takes the degraded
    path: SessionStart with matcher `startup` when the state is known at start, otherwise
    the hook that runs the degraded branch. "Shown" is a marker at
    `${CLAUDE_PLUGIN_DATA}/peer-hints/<peer>` in the **source** plugin's data dir, created
    atomically (create-if-absent; only the creator shows the hint); a marker that cannot be
    created withholds the hint, never repeats it. That dir is one per plugin, kept across
    plugin updates, and deleted on uninstall from the last place the plugin is installed
    unless `--keep-data`, so the marker lives exactly as long as the install
    (https://code.claude.com/docs/en/plugins-reference § Environment variables).
  - *Hook output*: the hint goes out as `systemMessage` with exit 0, which is shown to the
    user in the transcript; some events discard `systemMessage`, so a hint is emitted only
    from an event that shows it, and only from a synchronous hook (an async hook's
    `systemMessage` goes to Claude on the next turn, not to the user;
    https://code.claude.com/docs/en/hooks § How async hooks execute). Never
    `additionalContext`, which goes into the model's context, and never plain stdout, which
    on SessionStart, the prompt hooks (UserPromptSubmit, UserPromptExpansion) and
    PostModelSwitch is added to the model's context and on most other events goes only to
    the debug log, unseen
    (https://code.claude.com/docs/en/hooks).
  - *Detection (hooks)* prefers evidence of the peer's effect (a fresh sensor record for the
    hub, a `hooks.d` registration for statusline) over install records, and fails quiet:
    anything unreadable counts as present. The marketplace in the install command comes from
    the install record, as statusline's `_marketplace` does
    (`plugins/statusline/hooks/session_start.py`).
  - *Prose skills* keep no marker (background state belongs only in a hook-owning plugin,
    principle 3). The hint folds into the disclosure line in the run's final result, only
    when the degraded path changed it, at most once per session (the conversation is the
    record), with the frozen marketplace name `kmacmcfarlane`. Presence is read from the
    session's skill list.
  - *The switch*: `KMACMCFARLANE_NO_PEER_HINTS=1` hides every hint; a comma list of peer
    names (`KMACMCFARLANE_NO_PEER_HINTS=work-items,context-guard`) hides only those. The
    user sets it in the shell or in a settings `env` block, which sets variables for every
    session and its subprocesses (https://code.claude.com/docs/en/settings-reference § env);
    that a value set either way reaches a hook's environment and the Bash tool's is for the
    helper item (4bd4) to observe. Hooks read it from their environment; a prose skill reads
    it before showing a hint with one `echo "${KMACMCFARLANE_NO_PEER_HINTS-}"`, which is in
    the built-in read-only set that runs without a permission prompt in every mode
    (https://code.claude.com/docs/en/permissions § Read-only commands). Disclosure is never
    switched off.
  - Not peer hints: hard-dependency repair notices and migration warnings, which warn of
    breakage and may repeat.

## Placement rules

Where a new or moved thing goes. The full decision tree is in
[README.md § Where does a new thing go?](README.md); the short form:

1. Alters harness behavior (hooks, status line, `settings.json` writes)? → only a plugin
   whose stated aim *is* that behavior (`plugins/context-guard/` for the context system,
   `plugins/statusline/` for the status line's footer and the agent-panel rows
   (`subagentStatusLine`), `plugins/statusline-hub/` for the status-line slot and its
   settings entry, `plugins/sandbox/` for the checkout/worktree guard).
   Never attach it to a knowledge skill.
2. Content — knowledge, procedures and helper scripts for a domain or tool, never hooks or
   settings? → the expertise family, in its own marketplace (`kmac-expertise`,
   repo `claude-expertise`) — not this repo.
3. For web-UI chat sessions rather than a coding harness? → the `chat` family (home under
   review).
4. Otherwise, a harness capability: find its aim in the table below and use the **current
   home** column.
5. No aim fits? → new aim, new plugin. Write its catalog row first.

### Aim → home

Plugin names are **provisional** pending operator review. Every row below has landed: the
current home is the real home, and is where files go.

| Aim | Current home | Target home (planned) |
|---|---|---|
| Survive the finite context window (gate, checkpoint, rehydration, token-spend report) | `plugins/context-guard/` | `plugins/context-guard/` — **landed** (Phase 1) |
| Always-on status line (context left, plan usage, model, session name) | `plugins/statusline/` | `plugins/statusline/` — **landed** (3c48) |
| The status-line slot, shared (the owner-mode dispatcher and its hook registry; the embed-mode tee) | `plugins/statusline-hub/` | `plugins/statusline-hub/` — **landed** (F1, bfe2; owner mode F2, b28f) |
| Plan-before-code development flow, deep research fan-outs that feed an investigation series, and a standing librarian that takes custody of a repo's work | `plugins/dev-flow/` | `plugins/dev-flow/` — **landed** (Phase 3) |
| Research into sourced, verified findings, fact-checked answers and a curated knowledge base | `plugins/research/` | `plugins/research/` — **landed** (f4ef) |
| Repo-durable work items / work-source interface | `plugins/work-items/` | `plugins/work-items/` — **landed** (Phase 4) |
| Isolated execution (containers; the checkout/worktree convention and its guard) | `plugins/sandbox/` | `plugins/sandbox/` — **landed** (Phase 5) |
| Unattended agent loops over a backlog ("ralph") | `plugins/ralph/` | `plugins/ralph/` — **landed** (Phase 5) |
| Start a new repo for a thread of work, with an agent session launched on it | `plugins/create-repo/` | `plugins/create-repo/` — **landed** (2c77) |
| The agent–operator interface: what agents need from the operator, in a form they can act on where it appears (first: how decisions are raised and shown; then plain names for what they mention) | `plugins/operator-interaction/` | `plugins/operator-interaction/` — **landed** (9f98) |
| Declare each repo's ownership claim (CLAIM.md): what it owns, what next to it is not ours and whose, and its boundaries | `plugins/ownership/` | `plugins/ownership/` — **landed** (53d7) |
| Share one GPU host between agent sessions (a leased lock and queue, shared and exclusive slots, bounded waits) | `plugins/gpu-sharing/` | `plugins/gpu-sharing/` — **landed** (06b6) |
| Maintaining this kit itself | `plugins/kit-dev/` | `plugins/kit-dev/` — **landed** (Phase 6) |
| Stack expertise ("make Claude good at X"): content — knowledge, procedures and helper scripts for a domain or tool, never hooks or settings | the `kmac-expertise` marketplace (repo `claude-expertise`) — not this repo | moved to the expertise marketplace, live at github.com/kmacmcfarlane/claude-expertise — **landed** (Phase 2) |
| Web-UI chat-session skills | `plugins/chat/` | family home under review |

Retired at Phase 3: the deprecated plan-execution skill under the then-`claude-kit` plugin's
`skills/`, and its `agents/`, which existed only to serve it. Retired at Phase 6: the
`claude-kit` plugin itself. All are recoverable from git history on this branch. (The separate
umbrella **repo** `kmacmcfarlane/claude-kit` is unaffected and keeps its name.)

## Librarian
Scope: whole repo (except .claude-sandbox/ and .claude/)
Checks:
- (cd plugins/context-guard/hooks && python3 -m unittest discover -s tests -q)
- (cd plugins/statusline/hooks && python3 -m unittest discover -s tests -q)
- (cd plugins/sandbox/hooks && python3 -m unittest discover -s tests -q)
- (cd plugins/work-items/skills/work-items && python3 -m unittest discover -s tests -q)
- (cd plugins/context-guard/skills/usage-report && python3 -m unittest discover -s tests -q)
- (cd plugins/statusline-hub/hooks && python3 -m unittest discover -s tests -q)
- (cd plugins/dev-flow/skills/librarian-mode/scripts && python3 -m unittest discover -s tests -q)
- (cd plugins/research/skills/research/scripts && python3 -m unittest discover -s tests -q)
- (cd plugins/dev-flow && python3 -m unittest discover -s tests -q)
- (cd plugins/research && python3 -m unittest discover -s tests -q)
- (cd plugins/operator-interaction && python3 -m unittest discover -s tests -q)
- (cd plugins/ownership/skills/claim-md/scripts && python3 -m unittest discover -s tests -q)
- (cd plugins/gpu-sharing/skills/gpu-sharing/scripts && python3 -m unittest discover -s tests -q)
- (cd plugins/kit-dev && python3 -m unittest discover -s tests -q)
Push: main
