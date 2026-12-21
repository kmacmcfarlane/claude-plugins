"""Every check is proved by a mutant: a deliberate break that the named test must catch.

Each entry is a file (relative to the plugin), one or more exact (old, new) replacements
whose old string occurs exactly once (so the table cannot go stale silently), and the test
that must then fail. The whole plugin is copied to a temp dir, the mutant applied there,
and the named test run in the copy, bounded in time. A mutant whose test still passes, or
that only breaks the import, fails here. Strings that the text scans forbid are built from
parts.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import PLUGIN  # noqa: E402

PY = "skills/gpu-sharing/scripts/gpu_share.py"
MD = "skills/gpu-sharing/SKILL.md"
PROTO = "skills/gpu-sharing/references/protocol.md"
VAR = "${CLAUDE_PLUGIN_ROOT}"
RUN = 'python3 "' + VAR + '/skills/gpu-sharing/scripts/gpu_share.py"'
CLOCKS = "## Clocks\n"


def plant(line):
    """Put a line in protocol.md, before its Clocks section."""
    return PROTO, (CLOCKS, line + "\n\n" + CLOCKS)


def fence(line):
    return plant("```\n" + line + "\n```")


M = []


def mutant(name, test, file, *pairs):
    M.append((name, file, list(pairs), test))


E = "test_engine."
C = "test_concurrency."
T = "test_text."

# --- the lock, the write, signals
mutant("no flock", C + "Race.test_exclusive_race", PY,
       ("fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)", "None"))
mutant("in-place write", E + "Atomic.test_failed_save_leaves_state", PY,
       ("    tmp = TMP\n", "    tmp = STATE\n"))
mutant("no signal mask", E + "Atomic.test_signals_masked_in_locked_section", PY,
       ("    global LOCK_HELD\n    old = signal.pthread_sigmask(signal.SIG_BLOCK, MASKED)",
        "    global LOCK_HELD\n    old = signal.pthread_sigmask(signal.SIG_BLOCK, [])"))
mutant("no signal handler", C + "Signals.test_signal_latency_while_sleeping", PY,
       ("old = {s: signal.signal(s, _on_signal) for s in MASKED}", "old = {}"))
mutant("flag not checked while sleeping", C + "Signals.test_signal_latency_while_sleeping", PY,
       ("while nap > 0 and not _SIGNALS:", "while nap > 0:"))
mutant("signal keeps the ticket", C + "Signals.test_signal_inside_locked_section", PY,
       ('            st["tickets"].remove(t)\n            return f"ticket {tid} cancelled"',
        '            pass\n            return f"ticket {tid} cancelled"'))
mutant("format guard removed", E + "Atomic.test_format_guard", PY,
       ('if st["format"] > FORMAT:', "if False:"))
mutant("network fs allowed", E + "Init.test_network_fs_refused", PY,
       ("if typ and typ.startswith(NETWORK_FS):", "if False:"))
mutant("commands make the dir", E + "Init.test_missing_dir_refused_creates_nothing", PY,
       ("    if missing:\n        raise Fail(8, f\"no gpu-sharing state",
        "    if missing and not os.makedirs(d, exist_ok=True):\n        raise Fail(8, f\"no gpu-sharing state"))
# --- a refused command: the sweep's work saved, the body's discarded, no churn
mutant("refusal discards the sweep", E + "Refused.test_refusal_saves_the_sweep", PY,
       ("            if swept != loaded:\n                with contextlib.suppress(Fail):\n"
        "                    save_state(d, json.loads(swept))\n", "            pass\n"))
mutant("refusal saves the body's changes", E + "Refused.test_refusal_saves_no_partial_body_change",
       PY, ("save_state(d, json.loads(swept))", "save_state(d, st)"))
mutant("no-op refusal rewrites the state", E + "Refused.test_no_op_refusal_writes_nothing", PY,
       ("if swept != loaded:", "if True:"))
mutant("failed swept save replaces the refusal",
       E + "Refused.test_failed_swept_save_keeps_the_refusal", PY,
       ("                with contextlib.suppress(Fail):\n"
        "                    save_state(d, json.loads(swept))\n",
        "                save_state(d, json.loads(swept))\n"))
mutant("sweep's reclaim not marked freed", E + "Refused.test_refusal_saves_the_sweep", PY,
       ("        ctx.mark_freed()\n        swept = ", "        swept = "))
# --- leases, clocks, sweep
mutant("no grace", E + "Lease.test_stale_lease_reclaimed_after_lease_plus_grace", PY,
       ('+ h["lease_s"] + cfg["grace_s"]:', '+ h["lease_s"]:'))
mutant("expiry on the wall clock", E + "Lease.test_wall_clock_step_does_not_expire", PY,
       ('if now["bt"] < h["renewed_bt"] + h["lease_s"] + cfg["grace_s"]:',
        'if now["wall"] < h["renewed_wall"] + h["lease_s"] + cfg["grace_s"]:'))
mutant("boot change ignored", E + "Lease.test_boot_change_drops_all", PY,
       ('if st.get("boot_id") != boot:', "if False:"))
mutant("unclaimed grants kept", E + "Timeouts.test_unclaimed_grant_dropped", PY,
       ('if not h["claimed"] and now["bt"] - h["granted_bt"] > h["ttl_s"]:', "if False:"))
mutant("stored TTL ignored", E + "Timeouts.test_ticket_ttl_is_per_ticket", PY,
       ('if now["bt"] - t["polled_bt"] > t["ttl_s"]:',
        'if now["bt"] - t["polled_bt"] > cfg["ticket_ttl_s"]:'))
mutant("blind co-holder rule removed", E + "Sweep3.test_blind_coholder_keeps_it_stale", PY,
       ('return not before and reading["used"] <= floor + slack',
        'return reading["used"] <= floor + slack'))
mutant("holds granted after the reading counted",
       E + "Sweep3.test_blind_hold_granted_after_reading_left_out", PY,
       ('before = [o for o in others if o["granted_bt"] < reading["bt"]]', "before = others"))
# --- the queue and its waits
mutant("head passed", E + "Order.test_exclusive_blocks_later_shared", PY,
       ("break  # strict head-of-line", "continue  # strict head-of-line"))
PR = "test_priority."
mutant("a lower priority passes a waiting higher one",
       PR + "Strict.test_lower_fit_waits_behind_higher_head", PY,
       ("break  # strict head-of-line", "continue  # strict head-of-line"))
mutant("behind counts equal priorities", PR + "Status.test_behind_count_counts_only_higher", PY,
       ('behind = sum(1 for o in ahead if o["priority"] > t["priority"])  # check: behind-count',
        'behind = sum(1 for o in ahead if o["priority"] >= t["priority"])  # check: behind-count'))
mutant("strict priority sentence cut", T + "Rules.test_strict_priority_stated", MD,
       ("Priority is strict: a lower-priority ticket never runs while a higher-priority one waits,\n"
        "even when it would fit. ", ""))
GATE = 'for h in gating_holds(holds)):  # check: priority-gate'
mutant("no priority gate", PR + "Gate.test_lower_not_started_beside_higher_hold", PY,
       ('if any(h.get("priority", 0) > t["priority"] ' + GATE, "if False:  # check: priority-gate"))
mutant("the gate holds back equal priority", PR + "Gate.test_same_priority_shares", PY,
       ('if any(h.get("priority", 0) > t["priority"] ' + GATE,
        'if any(h.get("priority", 0) >= t["priority"] ' + GATE))
mutant("the gate skips server holds", PR + "Gate.test_server_hold_gates", PY,
       ("return list(holds)  # check: gate-servers",
        'return [h for h in holds if not h.get("server")]  # check: gate-servers'))
mutant("co-running sentence cut", T + "Rules.test_gate_stated", MD,
       ("A job never starts beside a running job of higher priority; a higher-priority job may start\n"
        "beside lower-priority ones when memory fits. ", ""))
AC = "test_accounting."
mutant("a hold counts at its budget only", AC + "Charge.test_overrun_counted_against_everyone", PY,
       ('return max(h["vram_mib"], use.get(h["id"], 0)) if sighted else h["vram_mib"]  # check: charge-max',
        'return h["vram_mib"]  # check: charge-max'))
mutant("a hold counts at its measured use only", AC + "Charge.test_under_budget_keeps_room", PY,
       ('return max(h["vram_mib"], use.get(h["id"], 0)) if sighted else h["vram_mib"]  # check: charge-max',
        'return use.get(h["id"], 0) if sighted else h["vram_mib"]  # check: charge-max'))
mutant("shrink raises a budget", AC + "Shrink.test_raise_refused_7", PY,
       ('if args.vram > h["vram_mib"]:  # check: shrink-only', 'if False:  # check: shrink-only'))
mutant("shrink grants nothing", AC + "Shrink.test_shrink_lowers_and_grants", PY,
       ("ctx.grant()  # check: shrink-grant", "pass  # check: shrink-grant"))
mutant("charge sentence cut", T + "Rules.test_charge_stated", MD,
       ("A hold counts at the larger of its budget and the\nmemory its processes are seen using; "
        "lower your budget with `shrink` when you know you need\nless. ", ""))
# --- dependencies, outcomes, the computed format, foreign writers (08ad D2)
DP = "test_deps."
mutant("an ineligible dependent stops the walk",
       DP + "Order.test_dependent_ahead_does_not_block_its_dependency", PY,
       ("continue  # check: dep-ineligible", "break  # check: dep-ineligible"))
mutant("a failed dependency ends nothing", DP + "Fail.test_after_ok_failure_ends_dependent_13", PY,
       ("if failed: ended += end_dependent(st, t, failed, now)  # check: dep-failed-ends",
        "if False: pass  # check: dep-failed-ends"))
mutant("one round of dependency ends", DP + "Fail.test_chain_ends_in_one_sweep", PY,
       ("while changed:  # check: dep-fixpoint", "for changed in (changed,):  # check: dep-fixpoint"))
mutant("a plain release meets --after-ok",
       DP + "Outcomes.test_plain_release_does_not_meet_after_ok", PY,
       ('return outcome == "ok"  # check: after-ok-needs-ok',
        'return outcome in ("ok", "released")  # check: after-ok-needs-ok'))
mutant("a vanished id read backwards", DP + "Vanished.test_vanished_id_rules", PY,
       ('return "met" if kind == "after" else "failed"  # check: dep-vanished',
        'return "failed" if kind == "after" else "met"  # check: dep-vanished'))
mutant("a holder's ticket need not name its holds",
       DP + "OneEntry.test_holder_ticket_must_name_its_holds", PY,
       ('if not set(own_hold_ids) <= set(t["after"]) | set(t["after_ok"]):  # check: own-hold-after',
        "if False:  # check: own-hold-after"))
mutant("wait while holding a named hold", DP + "OneEntry.test_wait_refused_while_holding_named_hold",
       PY, ("if held & named:  # check: wait-while-holding", "if False:  # check: wait-while-holding"))
mutant("a referenced outcome expires", DP + "Outcomes.test_referenced_outcome_kept_past_24h", PY,
       ('if oid in referenced or now["bt"] - o["bt"] < OUTCOME_KEEP_S:  # check: outcome-keep',
        'if now["bt"] - o["bt"] < OUTCOME_KEEP_S:  # check: outcome-keep'))
mutant("format 3 always", DP + "Format.test_format2_copy_works_without_dependents", PY,
       ('st["format"] = 3 if any(t.get("after") or t.get("after_ok") for t in st["tickets"]) else 2  # check: computed-format',
        'st["format"] = 3  # check: computed-format'))
mutant("a foreign write not compared", DP + "Foreign.test_format2_write_detected", PY,
       ('if (info.st_ino, info.st_mtime_ns) != (st.get("written_ino"), st.get("written_mtime_ns")):  # check: foreign-compare',
        "if False:  # check: foreign-compare"))
mutant("a foreign write forgotten", DP + "Foreign.test_older_write_then_new_write_still_warns", PY,
       ('st["foreign_bt"] = now["bt"]  # check: foreign-sticky',
        'st.pop("foreign_bt", None)  # check: foreign-sticky'))
# --- D2 fix round 1
mutant("a refusal's swept state saved unpruned",
       DP + "Prune.test_refused_request_after_a_sweep_stays_loadable", PY,
       ("prune_outcomes(st, clock())  # check: prune-on-save", "pass  # check: prune-on-save"))
mutant("a stored ticket's dependency fields read as present",
       DP + "Compat.test_ticket_without_dependency_fields", PY,
       ('named = set(t.get("after", [])) | set(t.get("after_ok", []))  # check: stored-deps',
        'named = set(t["after"]) | set(t["after_ok"])  # check: stored-deps'))
mutant("an ended ticket's reason kept only in ended",
       DP + "Fail.test_every_dependent_of_one_end_gets_13", PY,
       ('record_outcome(st, t["id"], "cancelled", now, why, code)  # check: ended-in-outcome',
        'record_outcome(st, t["id"], "cancelled", now)  # check: ended-in-outcome'))
mutant("--outcome on a ticket ignored", DP + "Outcomes.test_release_outcome_flag", PY,
       ('    if kind == "ticket" and args.outcome:\n        raise Fail(2,',
        '    if False:\n        raise Fail(2,'))
mutant("the write's mtime not chosen", DP + "Foreign.test_inode_reuse_with_same_coarse_mtime_detected",
       PY, ("os.utime(fd, ns=(chosen, chosen))  # check: foreign-mtime",
            "pass  # check: foreign-mtime"))
# --- yield and preemption (08ad D3)
PE = "test_preempt."
WF = ('fits = sum(charge(h, use, sighted) for h in others) + u_whatif + t["vram_mib"] <= cap  '
      '# check: whatif-fits')
mutant("the what-if always fits", PE + "Yield.test_no_yield_for_head_that_cannot_run", PY,
       (WF, "fits = True  # check: whatif-fits"))
mutant("the what-if counts budgets, not charges", PE + "Yield.test_whatif_uses_charges", PY,
       (WF, 'fits = sum(h["vram_mib"] for h in others) + u_whatif + t["vram_mib"] <= cap  '
            '# check: whatif-fits'))
mutant("the sighted what-if uses the live U", PE + "Yield.test_app_server_memory_not_permanent",
       PY, ('u_whatif = min([U] + [h["u_at_grant"] for h in B if h.get("u_at_grant") is not None])  '
            '# check: whatif-sighted', "u_whatif = U  # check: whatif-sighted"))
mutant("a higher-priority hold asked to yield",
       PE + "Yield.test_higher_hold_not_asked_to_yield_for_lower_head", PY,
       ('if h.get("priority", 0) > head["priority"]: return 0  # check: no-yield-up',
        "if False: return 0  # check: no-yield-up"))
PC = ('return 11 if (head.get("preempt") and head["priority"] > h.get("priority", 0) and '
      'h.get("preemptible")) else 10  # check: preempt-code')
mutant("equal priority preempts", PE + "Preempt.test_equal_priority_gets_10", PY,
       (PC, 'return 11 if (head.get("preempt") and head["priority"] >= h.get("priority", 0) and '
            'h.get("preemptible")) else 10  # check: preempt-code'))
mutant("a hold not preemptible gets 11", PE + "Preempt.test_non_preemptible_gets_10", PY,
       (PC, 'return 11 if (head.get("preempt") and head["priority"] > h.get("priority", 0)) '
            'else 10  # check: preempt-code'))
mutant("a dependency-blocked ticket is the head",
       PE + "Yield.test_dependency_blocked_ticket_raises_nothing", PY,
       ('head = next((t for t in queue_order(st["tickets"]) if deps_met(st, t)), None)  '
        '# check: head-eligible',
        'head = next(iter(queue_order(st["tickets"])), None)  # check: head-eligible'))
mutant("a gated exclusive head asks the lower holds", PE + "Yield.test_gated_exclusive_head_asks_no_one",
       PY, ("B = [] if higher else list(holds)  # check: exclusive-gated",
            "B = list(holds)  # check: exclusive-gated"))
mutant("no cost note on a shared grant", PE + "CostNote.test_shared_grant_prints_cost_note", PY,
       ("lines.append(f\"beside {o['holder']}: {o['cost_note']}\")  # check: cost-note",
        "pass  # check: cost-note"))
mutant("preemption never flagged ignored", PE + "Preempt.test_ignored_after_grace", PY,
       ('if now["bt"] - h["preempt_since_bt"] > cfg["preempt_grace_min"] * 60:  '
        '# check: preempt-ignored', "if False:  # check: preempt-ignored"))
# --- the command seam, ids, cancel, steppable verification, uid parity (08ad D4)
SE = "test_seam."
mutant("an entry id filed again makes a second entry", SE + "Ids.test_same_id_same_holder_returns_same_ticket",
       PY, ('if existing is not None and existing["holder"] == holder:  # check: id-idempotent',
            "if False:  # check: id-idempotent"))
mutant("an entry id of any form taken", SE + "Ids.test_bad_id_form_refused_2", PY,
       ("if not ENTRY_ID_RE.fullmatch(args.entry_id):  # check: id-form",
        "if False:  # check: id-form"))
mutant("a release of an ended id refused", SE + "Ids.test_release_of_ended_id_is_0", PY,
       ('if oid in st.get("outcomes", {}):  # check: release-outcome',
        "if False:  # check: release-outcome"))
mutant("a reported hold cancelled", SE + "Cancel.test_cancel_claimed_without_unreported_refused", PY,
       ('if h["claimed"] and not args.unreported:  # check: cancel-reported',
        "if False:  # check: cancel-reported"))
mutant("another account's PID attached", SE + "Uid.test_other_account_pid_refused", PY,
       ("if uid != os.geteuid():  # check: target-uid", "if False:  # check: target-uid"))
mutant("a body takes a reading", SE + "Seam.test_no_body_reads_or_sleeps", PY,
       ("def renew_body(ctx, args):", "def renew_body(ctx, args):\n    take_reading(ctx.cfg)"))
mutant("verification reads the local /proc", SE + "Verify.test_step_uses_injected_proc_view", PY,
       ("alive = procs.start(pid) == rec_start  # check: verify-injected",
        "alive = start_ticks(pid) == rec_start  # check: verify-injected"))
mutant("the queue uncapped", SE + "Caps.test_ticket_cap_refused_7", PY,
       ('if len(st["tickets"]) >= TICKETS_MAX:  # check: ticket-cap', "if False:  # check: ticket-cap"))
# 08ad D12: the cap is the head's reason (holds-cap-why), not a separate stop in the walk
mutant("holds uncapped", SE + "Caps.test_hold_cap_stops_grants", PY,
       ("if len(holds) >= HOLDS_MAX:  # check: holds-cap-why", "if False:  # check: holds-cap-why"))
mutant("controls kept in printed strings", SE + "Clean.test_status_strips_controls", PY,
       ('s = "".join(ch for ch in str(s) if ch.isprintable())', "s = str(s)"))
mutant("new ids 8 hex", SE + "Ids.test_new_ids_are_16_hex", PY,
       ('"id": args.entry_id or ("g-" + secrets.token_hex(8)),  # check: long-ids',
        '"id": args.entry_id or new_id("g-"),  # check: long-ids'))
# --- D4 fix round 1
mutant("run --id takes --entry-id", SE + "Ids.test_run_id_refuses_entry_id_2", PY,
       ('"cost_note", "entry_id")  # check: run-id-entry-id', '"cost_note")  # check: run-id-entry-id'))
mutant("an unknown owner told it is another account's", SE + "Uid.test_unknown_owner_refused_as_such",
       PY, ("if uid is None:  # check: uid-unknown", "if False:  # check: uid-unknown"))
mutant("a state over a cap called malformed", SE + "Caps.test_state_above_a_cap_refused_8", PY,
       ("if isinstance(st[k], list) and len(st[k]) > cap:  # check: cap-message",
        "if False:  # check: cap-message"))
mutant("no reserve", E + "FitsBeside.test_fits_beside", PY,
       ('return reading["total"] - cfg["reserve_mib"]', 'return reading["total"]'))
mutant("vram above the cap queued", E + "FitsBeside.test_vram_above_cap_refused", PY,
       ('if reading["ok"] and reading["total"] is not None and args.vram > cap_of(reading, cfg):',
        "if False:"))
mutant("holding holder may request", E + "OneEntry.test_holder_with_hold_refused", PY,
       ('own_hold_ids = [h["id"] for h in st["holds"] if h["holder"] == holder]',
        "own_hold_ids = []"))
mutant("ticketed holder may request", E + "OneEntry.test_holder_with_ticket_refused", PY,
       ('t = find(st["tickets"], "holder", holder)', "t = None"))
mutant("grant pass skips no holder", E + "OneEntry.test_grant_pass_skips_holder_with_hold", PY,
       ('if t["holder"] in {h["holder"] for h in st["holds"]}:', "if False:"))
mutant("holder lookup removed", E + "Holder.test_release_and_renew_by_holder", PY,
       ('if x["holder"] == holder:', "if False:"))
mutant("timeout never checked", E + "Timeouts.test_wait_timeout_exits_3_naming_holder", PY,
       ('if now["bt"] >= deadline:', "if False:"))
mutant("max-wait never checked", E + "Timeouts.test_max_wait_exits_4_ticket_gone", PY,
       ('if now["bt"] - t["requested_bt"] >= t["max_wait_s"]:', "if False:"))
mutant("acquire keeps its ticket", E + "Timeouts.test_acquire_timeout_cancels_its_ticket", PY,
       ('cancel=not getattr(args, "keep_ticket", False)', "cancel=False"))
mutant("immediate grant unclaimed", E + "Timeouts.test_immediate_grant_is_claimed", PY,
       ('granted["claimed"] = True', "pass"))
mutant("wait does not claim", E + "Timeouts.test_wait_claims_grant_and_is_idempotent", PY,
       ('h["claimed"] = True', "pass"))
# --- readings and the memory no hold accounts for
mutant("no ancestry", E + "Accounting.test_pilot_sighted_by_ancestry", PY,
       ("for _ in range(ANCESTRY_STEPS):", "for _ in range(1):"))
mutant("start time not compared", E + "Accounting.test_ancestor_start_time_must_match", PY,
       ("            if got == start:", "            if got is not None:"),
       ('keys[(at, rec["start_ticks"])] = h["id"]', 'keys[(at, start_ticks(at))] = h["id"]'))
mutant("blind U less budgets", E + "Accounting.test_blind_loaded_holder_refuses_shared", PY,
       ('return max(0, reading["used"] - floor), [], 0',
        'return max(0, reading["used"] - floor - sum(h["vram_mib"] for h in holds)), [], 0'))
mutant("empty list sighted", E + "Accounting.test_empty_readable_list_is_blind", PY,
       ('\n                    and listed >= used - floor - slack_card(r["total"]))', ")"))
mutant("sighted in any namespace", E + "Accounting.test_sighted_needs_initial_namespace", PY,
       ("own_pidns() == INIT_PIDNS and apps", "apps"))
# charges at max(budget, use) cover what the guard measures; its test hides the use (D11)
mutant("no measured guard", "test_accounting.Charge.test_measured_guard_still_guards", PY,
       ('if reading["measured"] and above + passed + t["vram_mib"] > cap:',
        "if False:"))
mutant("failed reading grants", E + "Readings.test_failed_reading_grants_nothing", PY,
       ('if rc != 0:\n            raise ValueError(f"exit {rc}")',
        'if False:\n            raise ValueError(f"exit {rc}")'))
mutant("reserve below floor allowed", E + "Readings.test_reserve_below_floor_refused", PY,
       ('if cfg["reserve_mib"] < cfg["idle_floor_mib"]:', "if False:"))
mutant("measure false reclaims", E + "Sweep3.test_measure_false_keeps_it_stale", PY,
       ('if not reading["measured"] or not reading["ok"]:\n        return False',
        'if not reading["measured"] or not reading["ok"]:\n        return True'))
mutant("a claimed hold released on a signal", C + "Signals.test_signal_on_a_claimed_hold_keeps_it",
       PY, ("return on_signal(d, cfg, tid, ours=extra)", "return on_signal(d, cfg, tid, ours=True)"))
mutant("signal in the granting wait ignored", C + "Signals.test_signal_during_the_granting_wait",
       PY, ("            if _SIGNALS:\n                return on_signal(d, cfg, tid, ours=extra)",
            "            if False:\n                return on_signal(d, cfg, tid, ours=extra)"))
mutant("signal in an immediate grant ignored",
       C + "Signals.test_signal_during_an_immediate_grant", PY,
       ('    if code == 0:\n        if _SIGNALS:\n            return on_signal(d, cfg, x["id"], ours=True)',
        '    if code == 0:\n        if False:\n            return on_signal(d, cfg, x["id"], ours=True)'))
mutant("timeout before grant", E + "Timeouts.test_wait_claims_grant_and_is_idempotent", PY,
       ('    ctx.grant()\n    h = find(st["holds"], "id", tid)',
        '    if now["bt"] >= deadline:\n'
        '        return "timeout", find(st["holds"], "id", tid), '
        '{"head": [], "lines": [], "why": None}\n'
        '    ctx.grant()\n    h = find(st["holds"], "id", tid)'))
mutant("sleep past the ticket's TTL", E + "Timeouts.test_poll_longer_than_ttl_keeps_the_ticket",
       PY, ('min(poll_s, nap_cap(extra["ttl_s"]), left)', "min(poll_s, left)"))
mutant("unlisted memory not counted", E + "Accounting.test_unlisted_memory_counted", PY,
       ('unlisted = max(0, reading["used"] - floor - sum(m for _, m in apps))', "unlisted = 0"))
mutant("old reading grants after a release",
       E + "Freed.test_reading_older_than_release_grants_nothing", PY,
       ('if reading["measured"] and reading["bt"] < st.get("freed_bt", float("-inf")):',
        "if False:"))
mutant("release time not recorded", E + "Freed.test_release_records_when", PY,
       ('self.st["freed_bt"] = max(self.st.get("freed_bt", 0), self.now["bt"])', "pass"))
mutant("lease and max-wait unchecked", E + "Timeouts.test_lease_and_max_wait_validated", PY,
       ('bounded("--max-wait", max_wait, 0, WEEK_MIN, lo_open=True)',
        'bounded("--max-wait", max_wait, -1, WEEK_MIN)'),
       ('bounded("--lease", args.lease, 1, DAY_S)', 'bounded("--lease", args.lease, -1, DAY_S)'))
mutant("save error escapes", E + "Atomic.test_failed_save_leaves_state", PY,
       ("        if isinstance(e, OSError):\n", "        if False:\n"))
mutant("init error escapes", E + "Atomic.test_init_failure_is_8", PY,
       ('    except OSError as e:\n        raise Fail(8, f"init failed',
        '    except ImportError as e:\n        raise Fail(8, f"init failed'))
mutant("acquire --json drops the warning", E + "Timeouts.test_acquire_json_carries_the_warning",
       PY, ('        data = dict(data, warning=extra["warning"])\n', ""))
mutant("freed_bt kept across a reboot", E + "Lease.test_boot_change_forgets_the_last_release",
       PY, ('st.pop("freed_bt", None)  # boot-time', 'pass  # boot-time'))
mutant("boot id error escapes", E + "Lease.test_unreadable_boot_id_is_8", PY,
       ("    except OSError as e:\n        raise Fail(8, f\"the host's boot id",
        "    except ImportError as e:\n        raise Fail(8, f\"the host's boot id"))
mutant("no upper bounds", E + "Timeouts.test_non_finite_and_huge_values_refused", PY,
       ("and lo <= v <= hi", "and lo <= v"))
mutant("no week cap on --est-min", E + "Timeouts.test_non_finite_and_huge_values_refused", PY,
       ('bounded("--est-min", args.est_min, 0, WEEK_MIN, lo_open=True)\n    ttl',
        'bounded("--est-min", args.est_min, 0, float("inf"), lo_open=True)\n    ttl'))
mutant("short ttl allowed", E + "Timeouts.test_non_finite_and_huge_values_refused", PY,
       ('bounded("--ttl", ttl, TTL_MIN_S, TTL_MAX_S)', 'bounded("--ttl", ttl, 0, TTL_MAX_S)'))
mutant("acquire checks its wait late", E + "Timeouts.test_non_finite_and_huge_values_refused",
       PY, ('def cmd_acquire(d, cfg, args):\n    check_wait(args.timeout, poll_of(args, cfg))\n',
            "def cmd_acquire(d, cfg, args):\n"))
mutant("a bad stored value breaks the view", E + "Timeouts.test_corrupt_stored_value_blocks_no_one",
       PY, ("    except (TypeError, ValueError, OverflowError, OSError):\n        return \"an unknown",
            "    except ZeroDivisionError:\n        return \"an unknown"))
mutant("signal in a granting request ignored",
       C + "Signals.test_signal_during_a_granting_request", PY,
       ("        if _SIGNALS:  # the caller never saw", "        if False:  # the caller never saw"))
mutant("no repo read as a repo", T + "Generic.test_outside_a_repo_is_not_a_repo",
       "skills/gpu-sharing/scripts/tests/test_text.py",
       ("    if gd.returncode != 0:\n        return False, None",
        "    if gd.returncode != 0:\n        return True, None"))
mutant("lease unbounded above", E + "Timeouts.test_every_cli_number_bounded", PY,
       ('bounded("--lease", args.lease, 1, DAY_S)', 'bounded("--lease", args.lease, 1, 1e999)'))
mutant("priority unbounded", E + "Timeouts.test_every_cli_number_bounded", PY,
       ('    bounded("--priority", args.priority, -PRIORITY_MAX, PRIORITY_MAX)\n', ""))
mutant("poll 0 falls back", E + "Timeouts.test_every_cli_number_bounded", PY,
       ('return cfg["poll_s"] if args.poll is None else args.poll', 'return args.poll or cfg["poll_s"]'))
mutant("config keys unbounded", E + "Timeouts.test_every_config_key_bounded", PY,
       ('        if not number(v, lo, hi) or (whole and not isinstance(v, int)):',
        '        if False:'))
mutant("grace unbounded", E + "Timeouts.test_every_config_key_bounded", PY,
       ('"grace_s": (0, DAY_S, True),', '"grace_s": (0, 1e999, True),'))
mutant("over-cap ticket blocks the queue", E + "Readings.test_over_cap_ticket_dropped_not_blocking",
       PY, ('        if t["vram_mib"] > cap_of(reading, cfg):', '        if False:'))
mutant("implausible reading accepted", E + "Readings.test_implausible_reading_refused", PY,
       ("        if used < 0 or not 0 < total <= MAX_MIB:", "        if False:"))
mutant("measured guard counts the floor twice", E + "Accounting.test_exact_cap_fits_an_idle_card",
       PY, ('if reading["measured"] and above + passed', 'if reading["measured"] and reading["used"] + passed'))
mutant("state shape unchecked", E + "Atomic.test_state_shape_checked", PY,
       ("    bad = shape_problem(st)\n", "    bad = None\n"))
mutant("deep state JSON escapes", E + "Atomic.test_deep_json_is_8", PY,
       ("    except (OSError, ValueError, RecursionError) as e:\n        raise Fail(8, f\"the state file",
        "    except (OSError, ValueError) as e:\n        raise Fail(8, f\"the state file"))
mutant("deep config JSON escapes", E + "Atomic.test_deep_json_is_8", PY,
       ("        except (OSError, ValueError, RecursionError) as e:\n            raise Fail(8, f\"config",
        "        except (OSError, ValueError) as e:\n            raise Fail(8, f\"config"))
mutant("half-made init left behind", E + "Atomic.test_failed_init_can_be_redone", PY,
       ("        for f in made + [os.path.join(d, STATE)]:", "        for f in []:"))
mutant("total at or below the reserve allowed", E + "Readings.test_total_not_above_reserve", PY,
       ('    if cfg["total_mib"] is not None and cfg["total_mib"] <= cfg["reserve_mib"]:',
        "    if False:"))
mutant("reading with no room above the reserve", E + "Readings.test_total_not_above_reserve", PY,
       ('        if (cfg["total_mib"] or total) <= cfg["reserve_mib"]:', "        if False:"))
mutant("a wedged reading hangs", C + "WedgedReading.test_wedged_reading_is_bounded", PY,
       ("            out, _ = p.communicate(timeout=timeout)", "            out, _ = p.communicate()"))
# --- recorded processes, sweep 2, namespaces (F2)
P = "test_process."
R = "test_run."
mutant("liveness ignores start time", P + "Sweep2.test_reused_pid_is_dead", PY,
       ("            if got == start:", "            if got is not None:"))
mutant("a zombie counts as alive", P + "Sweep2.test_zombie_is_dead", PY,
       ('st[0] == "X" or (st[0] == "Z" and threads(pid, root) <= 1)', 'st[0] == "X"'))
mutant("a zombie with running threads counted dead",
       P + "Sweep2.test_zombie_with_running_threads_is_alive", PY,
       ('(st[0] == "Z" and threads(pid, root) <= 1)', '(st[0] == "Z")'))
mutant("an unreadable entry read as gone", P + "Sweep2.test_unreadable_entry_is_unknown", PY,
       ("            return f.read()\n    except GONE:", "            return f.read()\n    except OSError:"))
mutant("an unreadable command line read as gone",
       P + "Attach.test_unreadable_command_line_refused_as_such", PY,
       ("            return f.read(1 << 20)\n    except GONE:",
        "            return f.read(1 << 20)\n    except OSError:"))
mutant("an unreadable host process ignored",
       P + "Namespaces.test_unreadable_host_process_makes_no_match_unknown", PY,
       ("        if self.unreadable:\n", "        if False:\n"))
mutant("dead records kept", P + "Sweep2.test_dead_records_dropped_beside_a_live_one", PY,
       ('h["pids"] = [r for r, s in zip(h["pids"], states) if s != "dead"]', "pass"))
mutant("a run log opened blocking", P + "RunLogs.test_status_skips_a_fifo", PY,
       ("fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW",
        "fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW"))
mutant("break reads run logs under the lock", P + "RunLogs.test_break_reads_no_log_under_the_lock",
       PY, ("pid_views(d, h, Procs(), logs=False)", "pid_views(d, h, Procs())"))
mutant("an unlistable /proc proves death",
       P + "Namespaces.test_unlistable_proc_makes_no_match_unknown", PY,
       ('                self.unreadable = f"{self.proc} cannot be listed ({e.strerror})"',
        "                pass"))
mutant("the wrapper's log opened blocking", R + "RunLog.test_fifo_at_the_log_path", PY,
       ("os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK", "os.O_CREAT | os.O_NOFOLLOW"))
mutant("the wrapper's log followed through a link", R + "RunLog.test_symlink_at_the_log_path",
       PY, ("os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK", "os.O_CREAT | os.O_NONBLOCK"))
mutant("kill across a reboot", R + "Kill.test_state_from_an_earlier_boot_refused", PY,
       ('    if st.get("boot_id") != boot_id():\n        raise Fail(7, "the state was written',
        '    if False:\n        raise Fail(7, "the state was written'))
mutant("sweep 2 removed", P + "Sweep2.test_dead_pids_reclaimed", PY,
       ('if h["pids"] and all(s == "dead" for s in states):', "if False:"))
mutant("sweep 2 on any dead PID", P + "Sweep2.test_dead_pids_reclaimed", PY,
       ('and all(s == "dead" for s in states)', 'and any(s == "dead" for s in states)'))
mutant("hidepid ignored for own PIDs", P + "Sweep2.test_dead_pid_hidden_by_hidepid_is_unknown",
       PY, ("if got is None and self.hidden:", "if False:"))
mutant("a foreign record checked as own", P + "Namespaces.test_nested_target_alive_by_its_tail",
       PY, ('if rec.get("pidns") in (None, self.own):', "if True:"))
mutant("last-entry match", P + "Namespaces.test_nested_target_alive_by_its_tail", PY,
       ('tail = rec.get("nspid")', 'tail = [rec.get("pid")]'))
mutant("resolution ignores start time", P + "Namespaces.test_tail_with_other_start_is_dead", PY,
       ("if ns[-len(tail):] == tail and live_start(host_pid, self.proc) == start:",
        "if ns[-len(tail):] == tail:"))
mutant("resolved outside the initial namespace",
       P + "Namespaces.test_checker_outside_the_initial_namespace_is_unknown", PY,
       ("        if not self.initial:\n", "        if False:\n"))
mutant("hidepid ignored in resolution", P + "Namespaces.test_hidepid_is_unknown", PY,
       ("        if self.hidden:\n", "        if False:\n"))
mutant("resolved records attribute nothing", P + "Namespaces.test_resolved_record_attributes",
       PY, ('keys[(at, rec["start_ticks"])] = h["id"]',
            'keys[(rec["pid"], rec["start_ticks"])] = h["id"]'))
mutant("argv stored in full", P + "Attach.test_full_command_line_never_stored", PY,
       ('first = raw.split(b"\\0", 1)[0].decode("utf-8", "replace")',
        'first = raw.decode("utf-8", "replace")'))
mutant("a missing PID attached", P + "Attach.test_missing_pid_refused", PY,
       ("if start is None or raw is None or live_start(pid) != start:", "if False:"))
mutant("PID unbounded", P + "Attach.test_pid_bounds", PY,
       ('bounded("--pid", p, 1, PID_MAX)', 'bounded("--pid", p, -PID_MAX, 2 * PID_MAX)'))
mutant("PIDs per hold uncapped", P + "Attach.test_pids_per_hold_capped", PY,
       ('if len(h["pids"]) + len(add) > MAX_PIDS:', "if False:"))
mutant("one process on two holds", P + "Attach.test_one_hold_per_process", PY,
       ('if o is not h and any(ident(r) in new for r in o["pids"]):', "if False:"))
mutant("detach keeps the old lease", P + "Attach.test_detach_renews_the_lease", PY,
       ("    touch(h, now)\n    return sorted", "    return sorted"))
# --- overtime, extend, break
mutant("no ten-minute floor", P + "Overtime.test_flag_and_threshold", PY,
       ("threshold = max(OVERTIME_MIN_S, 0.25 * est)", "threshold = 0.25 * est"))
mutant("no quarter of the estimate",
       P + "Overtime.test_threshold_is_a_quarter_of_a_long_estimate", PY,
       ("threshold = max(OVERTIME_MIN_S, 0.25 * est)", "threshold = OVERTIME_MIN_S"))
mutant("renew does not warn", P + "Overtime.test_renew_warns_and_still_renews", PY,
       ("    ot = overtime(hold, now)\n", "    ot = None\n"))
mutant("extend unbounded", P + "Overtime.test_extend_moves_the_end", PY,
       ('    bounded("--est-min", args.est_min, 0, WEEK_MIN, lo_open=True)\n    reading',
        "    reading"))
mutant("break without the operator", P + "Break.test_needs_the_operators_word", PY,
       ("    if not args.operator_approved:", "    if False:"))
mutant("break beside a live PID", P + "Break.test_refused_while_a_pid_lives", PY,
       ('        if live:\n            raise Fail(7, "\\n".join(',
        '        if False:\n            raise Fail(7, "\\n".join('))
mutant("break beside an unknown PID", P + "Break.test_refused_while_a_pid_is_unknown", PY,
       ('if v["state"] != "dead"]', 'if v["state"] == "alive"]'))
mutant("no fork guard", P + "ForkGuard.test_no_fork_under_the_lock", PY,
       ('    if LOCK_HELD:\n        raise RuntimeError("a fork inside',
        '    if False:\n        raise RuntimeError("a fork inside'))
# --- kill
mutant("kill without the operator", R + "Kill.test_needs_the_operators_word", PY,
       ("    if not args.operator_approved:", "    if False:"))
mutant("kill digest unchecked", R + "Kill.test_command_line_mismatch_refused", PY,
       ('if not rec.get("argv_sha256") or argv_digest(pid) != rec["argv_sha256"]:', "if False:"))
mutant("kill namespace unchecked", R + "Kill.test_namespace_mismatch_refused", PY,
       ('if not rec.get("target_ns") or ns != rec["target_ns"]:', "if False:"))
mutant("kill past an unreadable namespace", R + "KillResolved.test_unreadable_namespace_refused",
       PY, ("            raise Fail(7, f\"PID {pid}'s PID namespace cannot be read: nothing "
            "signalled\")", '            ns = rec["target_ns"]'))
mutant("kill start time unchecked", R + "Kill.test_start_time_checked_after_the_pidfd_opens", PY,
       ('        if live_start(pid) != rec["start_ticks"]:\n            raise Fail(7, f"PID {pid}\'s start',
        '        if False:\n            raise Fail(7, f"PID {pid}\'s start'))
mutant("kill an unknown PID", R + "KillResolved.test_refused_outside_the_host_namespace", PY,
       ('    if alive == "unknown":\n        raise Fail(7, f"PID {args.pid} cannot be checked',
        '    if False:\n        raise Fail(7, f"PID {args.pid} cannot be checked'))
mutant("kill without a pidfd", T + "Text.test_signals_only_through_a_pidfd", PY,
       ("signal.pidfd_send_signal(fd, sig)", "os.kill(pid, sig)"))
# --- run
mutant("run --id releases", R + "RunId.test_two_runs_under_the_drivers_hold", PY,
       ('        if acquired:\n            ctx.st["holds"].remove(h)',
        '        if True:\n            ctx.st["holds"].remove(h)'))
mutant("run --id leaves its PIDs", R + "RunId.test_two_runs_under_the_drivers_hold", PY,
       ("        detach_records(h, set(pids), ctx.now)\n", ""))
mutant("no release on exit", R + "Run.test_term_to_the_wrapper_releases_and_writes_exit_143", PY,
       ("        notes.append(end_hold(d, cfg, hid, acquired, attached or [os.getpid()], rc))",
        "        pass"))
mutant("no EXIT line", R + "Run.test_child_exit_code_and_release", PY,
       ('                log.write(f"EXIT {rc}\\n".encode())', "                pass"))
mutant("signals not forwarded", R + "Run.test_term_to_the_wrapper_releases_and_writes_exit_143",
       PY, ("    for pgid in _CHILD:", "    for pgid in []:"))
mutant("fork under the lock", R + "Detach.test_others_never_wait_on_a_detached_job", PY,
       ("        LOCK_HELD = True\n", ""),
       ("    pid = os.fork()\n    if pid == 0:\n"
        "        detached_wrapper(d, cfg, hid, acquired, cmd, r, w, env)\n",
        "    with locked(d):\n        pid = os.fork()\n        if pid == 0:\n"
        "            detached_wrapper(d, cfg, hid, acquired, cmd, r, w, env)\n"))
# --- clean slots and release verification (F3)
MS = "test_measure."
IN = "test_inspect."
mutant("clean ignores the idle test",
       MS + "Clean.test_clean_waits_while_a_released_holds_memory_settles", PY,
       ('            if not idle:\n                return "clean", f"clean: waits',  # 08ad D12: a kind
        '            if False:\n                return "clean", f"clean: waits'))
mutant("clean on its own idle test", MS + "Clean.test_clean_granted_on_a_card_inspect_calls_idle",
       PY, ("            idle, why = idle_card(reading, cfg)",
            '            idle, why = reading["used"] <= cfg["idle_floor_mib"], "strict"'))
mutant("a stuck clean head kept", MS + "Clean.test_clean_head_that_cannot_clear_ends_and_frees_the_queue",
       PY, ("        if clean_stuck(t, st, reading, cfg):", "        if False:"))
mutant("a stuck clean request kept", MS + "Clean.test_clean_request_on_a_non_idle_card_ends_at_once",
       PY, ("        if clean_stuck(t, st, reading, cfg):", "        if False:"))
mutant("clean ended with no settle time",
       MS + "Clean.test_clean_waits_while_a_released_holds_memory_settles", PY,
       ('            and reading["bt"] >= st.get("freed_bt", float("-inf")) + CLEAN_SETTLE_S\n',
        ""))
mutant("an ended clean waiter told unknown",
       MS + "Clean.test_clean_head_that_cannot_clear_ends_and_frees_the_queue", PY,
       ("    if t is None and ended_why(st, tid):", "    if False:"))
mutant("state kept at its old format", MS + "Format.test_state_is_written_as_this_format", PY,
       ('st["format"] = 3 if any(t.get("after") or t.get("after_ok") for t in st["tickets"]) else 2  # check: computed-format',
        "pass  # check: computed-format"))
mutant("unaccounted test ignores grants since",
       MS + "Verify.test_unaccounted_test_allows_for_grants_since", PY,
       ("        return U <= arg + slack + new,", "        return U <= arg + slack,"))
mutant("clean on a shared slot", MS + "Clean.test_clean_needs_exclusive", PY,
       ('        if args.mode != "exclusive":\n            raise Fail(2, "--clean',
        '        if False:\n            raise Fail(2, "--clean'))
mutant("clean without a reading", MS + "Clean.test_clean_refused_without_a_reading", PY,
       ('        if not cfg["measure"]:\n            raise Fail(7, "--clean',
        '        if False:\n            raise Fail(7, "--clean'))
mutant("verification passes at once", MS + "Verify.test_blind_never_drops_exits_6_at_its_timeout",
       PY, ("        if ok:\n            return True, [f\"verified",
            "        if True:\n            return True, [f\"verified"))
mutant("per-PID branch whenever PIDs are attached",
       MS + "Verify.test_app_server_not_freed_exits_6_and_records_nothing", PY,
       ("if sum(m for _, m, _ in mine) > slack:", 'if h["pids"]:'))
mutant("per-PID branch without ancestry", MS + "Verify.test_per_pid_release_by_ancestry", PY,
       ("if attributed(pid, keys) == hid]", "if keys.get((pid, start_ticks(pid))) == hid]"))
mutant("grants during verification left out",
       MS + "Verify.test_grant_during_verification_is_allowed_for", PY,
       ('new = sum(o["vram_mib"] for o in holds or [] if o["id"] not in known["ids"])',
        "new = 0"))
mutant("verification under the lock", MS + "Verify.test_grant_during_verification_is_allowed_for",
       PY, ('    ok, more, info = verify_release(d, cfg, reading, data["hold"]["id"], before, '
            'timeout_s)',
            '    with locked(d):\n        ok, more, info = verify_release(d, cfg, reading, '
            'data["hold"]["id"], before, timeout_s)'))
mutant("--verify-timeout unbounded", MS + "Verify.test_verify_timeout_bounded_before_anything_ends",
       PY, ('    bounded("--verify-timeout", timeout_s, 0, VERIFY_MAX_S)\n', ""))
mutant("verify_timeout_s unbounded", MS + "Verify.test_verify_timeout_bounded_before_anything_ends",
       PY, ('    "verify_timeout_s": (0, VERIFY_MAX_S, False),\n', ""))
# --- inspect (F3)
mutant("inspect: no slack in the memory test", IN + "Inspect.test_idle_within_the_slack", PY,
       ("    if used > floor + slack:", "    if used > floor:"))
mutant("inspect: attribution by the attached PID only",
       IN + "Inspect.test_grandchild_of_a_hold_is_its_and_busy", PY,
       ("for _ in range(ANCESTRY_STEPS):", "for _ in range(1):"))
mutant("inspect: a timed-out probe counted idle", IN + "Inspect.test_timed_out_probe_is_unknown",
       PY, ('.get(rc, "unknown") if why is None else "unknown"',
            '.get(rc, "unknown") if why is None else "idle"'))
mutant("inspect: a probe without pid_file covers every app",
       IN + "Inspect.test_probe_without_pid_file_covers_nothing", PY,
       ('if p["pid"] is not None and p["pid"] in a["chain"]]',
        'if p["pid"] is None or p["pid"] in a["chain"]]'))
mutant("inspect: blind memory ignored",
       IN + "Inspect.test_blind_high_memory_is_busy_and_says_what_it_cannot_see", PY,
       ('        if idle:\n            return "idle", [f"{used} MiB used, within the idle floor '
        '{floor} + slack {slack} "\n                            "MiB: memory only',
        '        if True:\n            return "idle", [f"{used} MiB used, within the idle floor '
        '{floor} + slack {slack} "\n                            "MiB: memory only'))
mutant("inspect: a failed reading judged idle", IN + "Inspect.test_failed_reading_is_unknown", PY,
       ('        return "unknown", [reading["error"]]', '        return "idle", [reading["error"]]'))
mutant("config permissions unchecked",
       IN + "Inspect.test_writable_config_refused_and_nothing_run_from_it", PY,
       ('    if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):\n        return f"{what} is group',
        '    if False:\n        return f"{what} is group'))
mutant("an untrusted config still loaded",
       IN + "Inspect.test_writable_config_refused_and_nothing_run_from_it", PY,
       ('                if bad:\n                    raise Fail(8, f"config refused: {bad}',
        '                if False:\n                    raise Fail(8, f"config refused: {bad}'))
mutant("state dir mode unchecked", IN + "Inspect.test_writable_state_dir_refused", PY,
       ('    bad = owner_only(os.fstat(fd), f"the state dir {d}")', "    bad = None"))
mutant("a probe program others can write runs",
       IN + "Inspect.test_probe_program_others_can_write_is_refused", PY,
       ('    if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):\n        return None, f"{real} is group',
        '    if False:\n        return None, f"{real} is group'))
mutant("a stale pid_file vouches", IN + "Inspect.test_stale_pid_file_vouches_for_nothing", PY,
       ("    if info.st_mtime < began - 1:", "    if False:"))
mutant("no total probe budget", IN + "Inspect.test_probes_share_one_time_budget", PY,
       ("        elif left <= 0:", "        elif False:"))
mutant("inspect takes the lock", IN + "Inspect.test_read_only_and_lock_free", PY,
       ("        return _inspect(args)",
        "        with locked(resolve_dir(args.dir)):\n            return _inspect(args)"))
mutant("inspect makes the dir", IN + "Inspect.test_runs_before_init_and_creates_nothing", PY,
       ("    view, notes, cfg, st = [], [], None, None\n",
        "    view, notes, cfg, st = [], [], None, None\n    os.makedirs(d, exist_ok=True)\n"))
mutant("inspect exits 1 on busy", IN + "Inspect.test_exit_0_for_every_verdict", PY,
       ("    return 0, lines, dict(data, reading=",
        '    return (1 if verdict == "busy" else 0), lines, dict(data, reading='))
mutant("inspect: a pid_file that is not a file read", IN + "Inspect.test_fifo_pid_file_never_blocks",
       PY, ('            return None, "pid_file is not a regular file"', "            pass"))
mutant("a probe's name run, not its real file",
       IN + "Inspect.test_symlinked_probe_program_runs_its_real_file", PY,
       ("    spots, real, why = link_spots(path)\n",
        "    spots, _, why = link_spots(path)\n    real = path\n"))
mutant("folders above a probe program unchecked",
       IN + "Inspect.test_program_in_a_writable_folder_refused", PY,
       ("    bad = tree_problem(real, real) or links_problem(spots, real)\n",
        "    bad = links_problem(spots, real)\n"))
mutant("a symlinked probe program judged by its link's folder",
       IN + "Inspect.test_symlink_to_a_program_in_a_writable_folder_refused", PY,
       ("    bad = tree_problem(real, real) or links_problem(spots, real)\n",
        "    bad = tree_problem(path, path) or links_problem(spots, real)\n"))
mutant("a probe run by its name again", IN + "Inspect.test_a_swap_after_the_check_runs_the_checked_file",
       PY, ("left), executable=real)", "left), executable=None)"))
mutant("a pid_file others can write vouches",
       IN + "Inspect.test_pid_file_others_can_write_vouches_for_nothing", PY,
       ("        if info.st_uid not in (os.getuid(), 0) or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):\n"
        "            return None, (\"pid_file",
        "        if False:\n            return None, (\"pid_file"))
mutant("a planted temp file followed", MS + "StateDir.test_planted_tmp_symlink_never_followed", PY,
       ("        with contextlib.suppress(FileNotFoundError):\n            os.unlink(tmp, dir_fd=dfd)\n", ""),
       ("os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC",
        "os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_CLOEXEC"))
mutant("folders above the state dir unchecked",
       MS + "StateDir.test_state_dir_below_a_writable_folder_refused", PY,
       ('        bad = tree_problem(fd_path(fd, d), f"the state dir {d}")\n', "        bad = None\n"))
mutant("probes unchecked in the config", IN + "Inspect.test_probes_bounded_in_config", PY,
       ('    bad = probes_problem(cfg["probes"])\n    if bad:',
        '    bad = probes_problem(cfg["probes"])\n    if False:'))
mutant("probe output uncapped", IN + "Inspect.test_probe_keeps_at_most_the_cap", PY,
       ("buf += chunk[:max(0, PROBE_READ_CAP - len(buf))]", "buf += chunk"))
mutant("probe wait unbounded", IN + "Inspect.test_probe_child_holding_the_pipe_is_bounded", PY,
       ("ready = select.select([fd], [], [], left)[0] if left > 0 else []", "ready = [fd]"))
mutant("never-a-grant line cut", T + "Text.test_inspect_is_never_a_grant", MD,
       ("; it is information, never a\ngrant", "; it is a\ngrant"))
# --- text
mutant("rule 5 cut", T + "Text.test_rules_present", MD,
       ("5. Kills and breaks of someone else's hold are the operator's decision; ", "5. "))
mutant("exit row changed", T + "Text.test_exit_table_parity", MD,
       ("| 7 | refused by a rule |", "| 7 | refused |"))
mutant("kill tool in a fenced command", T + "Text.test_process_safety",
       *fence("p" + "kill -f job"))
mutant("a load query in the script", T + "Text.test_process_safety", PY,
       ("MASKED = (", 'QUERY = "--query-gpu=' + "utiliz" + 'ation"\nMASKED = ('))
mutant("relative script run", T + "Text.test_runs_by_plugin_root", MD,
       (RUN + " init", "python3 scripts/gpu_share.py init"))
mutant("plugin root in a reference", T + "Text.test_runs_by_plugin_root",
       *fence(RUN + " status"))
mutant("plugin root line cut", T + "Text.test_plugin_root_line", MD,
       ("**Plugin root:** `" + VAR + "`. Loading", "Loading"))
mutant("extra frontmatter key", T + "Text.test_frontmatter", MD,
       ("name: gpu-sharing\n", "name: gpu-sharing\nversion: 1\n"))
mutant("asset not linked", T + "Text.test_every_file_linked", MD,
       ("`assets/config.example.json` shows every key", "an example shows every key"),
       ("- `assets/config.example.json`: the host", "- the example: the host"))
for what, line in (("an IP address", ".".join(["10", "20", "30", "40"])),
                   ("a home path", "/" + "home/someone/x"),
                   ("a user-at-host form", "someone" + "@" + "gpu-box"),
                   ("a LAN host name", "gpu-box." + "lan"),
                   ("a big card in GiB", "64 " + "GiB"),
                   ("a big card in config", '"total_mib": ' + "65536")):
    mutant("planted " + what, T + "Generic.test_generic_scan", *plant(line))

# --- remote use, outputs and the recipes (F6)
INT = "skills/gpu-sharing/references/integration.md"
REM = "skills/gpu-sharing/references/remote.md"
RC = "test_recipes."
RM = "test_remote."
FE = "test_fetch."
TUNNEL = "ssh -o ExitOnForwardFailure=yes -o BatchMode=yes -o ConnectTimeout=30 -N"
mutant("stream arguments unquoted", RM + "Stream.test_hostile_arguments_arrive_intact_and_run_nothing",
       REM, ("\"python3 -I - $(printf '%q ' \"$@\")\"", "\"python3 -I - $*\""))
mutant("stream without BatchMode", RM + "Stream.test_only_the_inference_host_with_batch_mode", REM,
       ("ssh -o BatchMode=yes -o ConnectTimeout=30 <inference-host> \"python3",
        "ssh -o ConnectTimeout=30 <inference-host> \"python3"))
mutant("stream unguarded", RM + "Stream.test_unfilled_root_sends_nothing", REM,
       ('gpu_share_remote() { R="<plugin root>"; case $R in /*) ssh',
        'gpu_share_remote() { R="<plugin root>"; case $R in *) ssh'))
mutant("tunnel without ExitOnForwardFailure", RM + "Tunnels.test_forward_failure_ends_the_start",
       REM, (TUNNEL, "ssh -o BatchMode=yes -o ConnectTimeout=30 -N"))
mutant("tunnel without BatchMode", RM + "Tunnels.test_start_then_stop_by_saved_pid", REM,
       (TUNNEL, "ssh -o ExitOnForwardFailure=yes -o ConnectTimeout=30 -N"))
mutant("tunnel stopped without the argv check", RM + "Tunnels.test_a_reused_pid_is_never_signalled",
       REM, ('if cat "/proc/$p/cmdline" 2>/dev/null | cmp -s - "$t/<name>.argv"; then kill',
             "if true; then kill"))
mutant("another host named", RM + "OnlyTheInferenceHost.test_every_ssh_reaches_only_the_inference_host",
       REM, ('ssh -o BatchMode=yes -o ConnectTimeout=30 <inference-host> "umask 077',
             'ssh -o BatchMode=yes -o ConnectTimeout=30 <gpu-host> "umask 077'))
mutant("host copy left as .new", RM + "Stream.test_host_copy_installed_whole_and_private", REM,
       (" && mv '<host copy path>.new' '<host copy path>'", ""))
mutant("watcher stops after a job that ran", RC + "Watcher.test_runs_each_job_once_attached_when_free",
       INT, ("""  grep -q '"ran": true' "$res" && continue""", "  :"))
mutant("watcher releases by name at exit", RC + "Watcher.test_a_live_hold_of_the_same_name_is_left_alone",
       INT, ("""2>/dev/null; [ -n "$res" ] && rm -f "$res"' EXIT""",
             """2>/dev/null; [ -n "$res" ] && rm -f "$res"; gpu_share release --holder "$holder"' EXIT"""))
STOP = """[ -n "$pid" ] && kill "$pid" 2>/dev/null; [ -n "$pid" ] && wait "$pid" 2>/dev/null; """
TAKE = "take() {  # acquire in the background"
mutant("watcher does not stop its run at exit",
       RC + "Watcher.test_signal_to_the_watcher_alone_ends_the_job_before_the_release", INT,
       ("trap '" + STOP + """[ -n "$res" ] && rm -f "$res"' EXIT""",
        """trap '[ -n "$res" ] && rm -f "$res"' EXIT"""))
mutant("driver releases under a live run",
       RC + "SeriesDriver.test_an_untrapped_fatal_signal_ends_the_job_before_the_release", INT,
       (TAKE, """trap '[ -n "$H" ] && gpu_share release --id "$H" >/dev/null' EXIT\n""" + TAKE))
mutant("driver acquires in the foreground",
       RC + "SeriesDriver.test_term_during_a_blocked_acquire_leaves_nothing", INT,
       ('  gpu_share_bg acquire --json --holder "$holder" --purpose "<series>"',
        '  gpu_share acquire --json --holder "$holder" --purpose "<series>"'))
mutant("launcher acquires in the foreground",
       RC + "Launcher.test_term_during_a_blocked_acquire_leaves_nothing", INT,
       ('gpu_share_bg acquire --json --holder "$holder" --purpose "<server> up"',
        'gpu_share acquire --json --holder "$holder" --purpose "<server> up"'))
SIGS = ("""trap 'trap "" TERM INT HUP; exit 143' TERM; trap 'trap "" TERM INT HUP; exit 130' INT; """
        """trap 'trap "" TERM INT HUP; exit 129' HUP\n""")
LSIG = SIGS + "res=$(mktemp) || exit 1\ngpu_share_bg acquire"
mutant("one exit code for every signal", RC + "Launcher.test_hup_exits_129", INT,
       (LSIG, LSIG.replace("exit 129' HUP", "exit 143' HUP")))
DSIG = SIGS + "res=$(mktemp) || exit 1\ntake()"
mutant("signals not ignored in the EXIT trap",
       RC + "SeriesDriver.test_a_second_signal_does_not_cut_the_exit_trap_short", INT,
       (DSIG, DSIG.replace('trap "" TERM INT HUP; ', "")))
mutant("driver's run not exec'd", RC + "SeriesDriver.test_signal_to_the_driver_alone_ends_the_job_before_the_release",
       INT, ('  gpu_share_bg run --id "$H" -- <run command> "$run" & pid=$!',
             '  gpu_share run --id "$H" -- <run command> "$run" & pid=$!'))
mutant("driver releases by name", RC + "SeriesDriver.test_a_second_driver_of_the_same_name_releases_nothing",
       INT, (TAKE, """trap 'gpu_share release --holder "$holder" >/dev/null' EXIT\n""" + TAKE))
CHECK = ('if [ -L "$t" ] || [ ! -d "$t" ] || [ ! -O "$t" ] || '
         '[ -n "$(find "$t" -maxdepth 0 -perm /022)" ]; then')
LAX = 'if [ -L "$t" ] || [ ! -d "$t" ] || [ ! -O "$t" ]; then'
mutant("tunnel start in a folder others write", RM + "Tunnels.test_a_folder_others_can_write_is_refused",
       REM, ('mkdir -m 700 "$t"\n' + CHECK, 'mkdir -m 700 "$t"\n' + LAX))
mutant("tunnel stop in a folder others write", RM + "Tunnels.test_a_folder_others_can_write_is_refused",
       REM, ('t="<tunnel dir>"\n' + CHECK, 't="<tunnel dir>"\n' + LAX))
# a symlink is refused twice over: by `-L` and by find, which judges the link itself
mutant("tunnel folder through a symlink", RM + "Tunnels.test_a_symlinked_folder_is_refused",
       REM, ('mkdir -m 700 "$t"\n' + CHECK,
             'mkdir -m 700 "$t"\nif [ ! -d "$t" ] || [ ! -O "$t" ] || '
             '[ -n "$(find -L "$t" -maxdepth 0 -perm /022)" ]; then'))
mutant("unit stop line by id", RC + "OneJobUnit.test_refused_start_then_stop_line", INT,
       ("ExecStopPost=-<host copy path> release --holder unit:%n",
        "ExecStopPost=-<host copy path> release --id unit:%n"))
mutant("attach without the holder lookup", RC + "OneJobUnit.test_start_attach_stop", PY,
       ('    if getattr(args, "holder", None) is not None:\n        kind, h = entry_by_holder(',
        "    if False:\n        kind, h = entry_by_holder("))
mutant("driver not attached", RC + "SeriesDriver.test_one_hold_across_runs_released_at_exit", INT,
       (' && gpu_share attach --id "$H" --pid $$ >/dev/null\n}', "\n}"))
mutant("driver without its EXIT trap", RC + "SeriesDriver.test_one_hold_across_runs_released_at_exit",
       INT, ('holder="<series name>"; H=; pid=; res=; failed=\ntrap ',
             'holder="<series name>"; H=; pid=; res=; failed=\n: '))
mutant("no id read from the file at exit",
       RC + "SeriesDriver.test_a_grant_printed_before_the_signal_is_released_from_the_id_file", INT,
       ('holder="<series name>"; H=; pid=; res=; failed=\ntrap \'rc=$?; ' + STOP
        + '[ -n "$H" ] || H=$(hold_id < "${res:-/dev/null}"); ',
        'holder="<series name>"; H=; pid=; res=; failed=\ntrap \'rc=$?; ' + STOP))
mutant("a tunnel never ends by itself", RM + "Tunnels.test_a_tunnel_never_stopped_ends_with_its_home",
       "skills/gpu-sharing/scripts/tests/fake_ssh.sh",
       ('  while [ -d "${FAKE_SSH_HOME:?}" ]; do sleep 0.2; done', "  while :; do sleep 0.2; done"))
mutant("a leftover process passes", RM + "Leftovers.test_a_leftover_fails_the_test_and_is_stopped",
       "skills/gpu-sharing/scripts/tests/hosttools.py",
       ('        self.assertEqual([a for _, a in left], [], "processes outlived the test")', "        pass"))
mutant("driver never yields", RC + "SeriesDriver.test_yield_at_a_break", INT,
       ('    10) gpu_share release --id "$H" >/dev/null; H=; take || exit 1 ;;  # yield at this break\n',
        ""))
mutant("launcher does not stop its server at exit", RC + "Launcher.test_holds_while_up_and_term_releases",
       INT, (LSIG, LSIG.replace("\ngpu_share_bg acquire",
                                """\ntrap 'gpu_share release --id "$H" >/dev/null' EXIT\ngpu_share_bg acquire""")))
mutant("fetch follows symlinks", FE + "Fetch.test_symlinks_and_special_files_left_out_without_blocking",
       PY, ("info = os.stat(name, dir_fd=fd, follow_symlinks=False)",
            "info = os.stat(name, dir_fd=fd, follow_symlinks=True)"),
       ("f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,",
        "f = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC,"))
mutant("a symlinked tag followed", FE + "Fetch.test_symlinked_tag_or_out_refused", PY,
       ("        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,\n"
        "                     dir_fd=parent)",
        "        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC,\n"
        "                     dir_fd=parent)"))
mutant("a tag others can write fetched", FE + "Fetch.test_tag_writable_by_others_refused", PY,
       ("    bad = owner_only(os.fstat(fd), what)\n    if bad:", "    bad = None\n    if bad:"))
mutant("fetch size unbounded", FE + "Fetch.test_size_bound_refuses_before_writing", PY,
       ('        if seen["bytes"] > cap_mib << 20:', "        if False:"))
mutant("fetch entries unbounded", FE + "Fetch.test_entry_and_depth_bounds", PY,
       ("            if listed[0] > FETCH_ENTRIES_MAX:", "            if False:"))
mutant("fetch depth unbounded", FE + "Fetch.test_entry_and_depth_bounds", PY,
       ("            if depth + 1 > FETCH_DEPTH_MAX:", "            if False:"))
mutant("tar not under the tag", FE + "Fetch.test_top_entry_is_the_tag_and_no_owner_names", PY,
       ('ti = tarfile.TarInfo("/".join((tag,) + parts))', 'ti = tarfile.TarInfo("/".join(parts))'))
mutant("a tag may hold a slash", FE + "Fetch.test_bad_tags_and_json_refused", PY,
       ('c in "._-"', 'c in "._-/"'))
mutant("a shrunk file not padded", FE + "Fetch.test_a_file_that_shrinks_is_padded_to_its_header",
       PY, ("            b = bytes(min(n, FETCH_CHUNK))", '            return b""'))
mutant("the job not given its folder", FE + "RunTag.test_job_gets_its_folder", PY,
       ("                                             env=env)",
        "                                             env=None)"))
mutant("the tag made after the hold", FE + "RunTag.test_refused_tag_takes_no_hold", PY,
       ("    env = None\n    if args.tag is not None:  # made before any hold is taken, so a refusal "
        "leaves none\n        env = dict(os.environ, GPU_SHARING_OUT=make_out(d, check_tag(args.tag)))\n",
        "    env = None\n"),
       ("        if args.detach:\n            return detach(d, cfg, hid, acquired, cmd, env)",
        "        if args.tag is not None:\n"
        "            env = dict(os.environ, GPU_SHARING_OUT=make_out(d, check_tag(args.tag)))\n"
        "        if args.detach:\n            return detach(d, cfg, hid, acquired, cmd, env)"))

# --- path hardening (b89c): link places, interpreters, reading commands, pid_file, runs/
NO_LINKS = ("    bad = tree_problem(real, real) or links_problem(spots, real)\n",
            "    bad = tree_problem(real, real)\n")
mutant("a probe link in a writable folder trusted",
       IN + "Inspect.test_symlink_sitting_in_a_writable_folder_refused", PY, NO_LINKS)
mutant("a probe program's own folder link unchecked",
       IN + "Inspect.test_folder_link_on_the_programs_own_path_refused", PY, NO_LINKS)
mutant("link places unbounded", IN + "Inspect.test_too_many_symlinks_refused", PY,
       ("        if hops > SYMLINK_HOPS:", "        if False:"))
mutant("a relative link resolved from /",
       IN + "Inspect.test_link_spots_follow_relative_and_parent_targets", PY,
       ('        if target.startswith("/"):\n            cur = "/"',
        '        if True:\n            cur = "/"'))
mutant("a link's .. ignored", IN + "Inspect.test_link_spots_follow_relative_and_parent_targets",
       PY, ("            cur = os.path.dirname(cur)\n            continue", "            continue"))
mutant("a script's interpreter unchecked",
       IN + "Inspect.test_interpreter_in_a_writable_folder_refused", PY,
       ("        bad = interpreter_problem(real, info, depth, notes)", "        bad = None"))
mutant("a relative interpreter looked up", IN + "Inspect.test_relative_interpreter_refused", PY,
       ('    if not os.path.isabs(interp):\n        return f"{real} names',
        '    if False:\n        return f"{real} names'))
mutant("interpreters followed without end", IN + "Inspect.test_self_naming_interpreter_bounded",
       PY, ("    if depth >= SHEBANG_DEPTH:", "    if False:"))
mutant("a reading program run unchecked",
       IN + "ReadingCommands.test_program_in_a_writable_folder_refused_and_not_run", PY,
       ('    if why:\n        raise ValueError(f"{key} refused, not run',
        '    if False:\n        raise ValueError(f"{key} refused, not run'))
mutant("a reading command found on PATH unchecked",
       IN + "ReadingCommands.test_bare_name_found_on_path_and_checked", PY,
       ("        name = found\n    elif", "        return found, None\n    elif"))
mutant("a relative PATH entry trusted", IN + "ReadingCommands.test_relative_path_entry_refused",
       PY, ("        if not os.path.isabs(found):", "        if False:"))
mutant("a relative reading program trusted",
       IN + "ReadingCommands.test_relative_program_path_refused", PY,
       ("    elif not os.path.isabs(name):", "    elif False:"))
mutant("a reading command run by its name again",
       IN + "ReadingCommands.test_a_swap_after_the_check_runs_the_checked_file", PY,
       ("return HOST.run(argv, READ_TIMEOUT_S, executable=real)",
        "return HOST.run(argv, READ_TIMEOUT_S, executable=None)"))
mutant("a symlinked pid_file followed", IN + "Inspect.test_symlinked_pid_file_vouches_for_nothing",
       PY, ("fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)\n"
            "    except OSError as e:\n        return None, (f\"pid_file",
            "fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)\n"
            "    except OSError as e:\n        return None, (f\"pid_file"))
mutant("folders above a pid_file unchecked",
       IN + "Inspect.test_pid_file_in_a_writable_folder_vouches_for_nothing", PY,
       ('bad = bad or tree_problem(real, "pid_file") or links_problem(spots, real)',
        "bad = bad or links_problem(spots, real)"))
mutant("links on the way to a pid_file unchecked",
       IN + "Inspect.test_pid_file_through_a_folder_link_in_a_writable_folder_vouches_for_nothing",
       PY, ('bad = bad or tree_problem(real, "pid_file") or links_problem(spots, real)',
            'bad = bad or tree_problem(real, "pid_file")'))
mutant("run logs opened by path, not under the state dir's descriptor",
       R + "RunLog.test_log_lands_in_the_state_dir_opened", PY,
       ("sub_dir(dir_fd(d), RUNS,", "sub_dir(None, os.path.join(d, RUNS),"))
mutant("a runs/ others can write used", R + "RunLog.test_runs_others_can_write_refused", PY,
       ("    bad = owner_only(os.fstat(fd), what)\n    if bad:", "    bad = None\n    if bad:"))
mutant("a symlinked runs/ followed", R + "RunLog.test_runs_symlink_refused", PY,
       ("        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,\n"
        "                     dir_fd=parent)",
        "        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC,\n"
        "                     dir_fd=parent)"))
mutant("init leaves an existing dir's mode", E + "Init.test_existing_empty_dir_made_private", PY,
       ("            os.fchmod(fd, 0o700)", "            pass"))
# --- fix round 1 (b89c)
mutant("a program resolved twice", IN + "Inspect.test_link_swapped_for_a_file_before_the_walk_refused",
       PY, ("    spots, real, why = link_spots(path)\n",
            "    real = os.path.realpath(path)\n    spots, _, why = link_spots(path)\n"))
mutant("a pid_file's walk not matched to the file opened",
       IN + "Inspect.test_pid_file_folder_link_swapped_before_the_walk_vouches_for_nothing", PY,
       ("        if not bad and end != real:", "        if False:"))
mutant("a #! line split at any whitespace", IN + "Inspect.test_interpreter_split_at_space_and_tab_only",
       PY, ('    end = min((i for i in (line.find(b" "), line.find(b"\\t"), line.find(b"\\0")) if i >= 0),\n'
            '              default=len(line))',
            '    end = len(line.split()[0]) if line.split() else 0'))
mutant("an exec-only program refused",
       IN + "Inspect.test_program_its_mode_bits_do_not_let_us_read_accepted_with_a_note",
       PY, ("        if err.errno == errno.EACCES and not mode_lets_read(info):", "        if False:"))
mutant("a run log that is not a file written", R + "RunLog.test_fifo_with_a_reader_at_the_log_path",
       PY, ('        if not stat.S_ISREG(os.fstat(fd).st_mode):\n            raise OSError(f"run log',
            '        if False:\n            raise OSError(f"run log'))
# --- backfill at the head's priority (08ad D12)
BF = "test_backfill."
mutant("the backfill scan passes a lower priority", BF + "Grant.test_lower_priority_never_backfills",
       PY, ('if not backfill_tier_ok(c, head, st["holds"]): break  # check: backfill-scan',
            "pass  # check: backfill-scan"))
mutant("backfill admits a lower priority", BF + "Grant.test_lower_priority_never_backfills", PY,
       ('return c["priority"] == head["priority"]  # check: backfill-tier',
        'return c["priority"] <= head["priority"]  # check: backfill-tier'))
mutant("a measured-only head has an ETA", BF + "Eta.test_measured_only_head_has_no_eta", PY,
       ('if kind == "measured": return None  # check: eta-measured',
        "if False: return None  # check: eta-measured"))
R1 = ('ok_time = c.get("preemptible") or (eta is not None and now["bt"] + c["est_min"] * 60 '
      '<= eta)  # check: backfill-rule1')
mutant("backfill ignores rule 1", BF + "Grant.test_too_long_not_preemptible_waits", PY,
       (R1, "ok_time = True  # check: backfill-rule1"))
mutant("a preemptible ticket needs an ETA", BF + "Grant.test_preemptible_backfills_without_eta",
       PY, (R1, 'ok_time = eta is not None and now["bt"] + c["est_min"] * 60 <= eta  '
                '# check: backfill-rule1'))
mutant("backfill never stops", BF + "Stop.test_no_backfill_after_stop_min", PY,
       ('if cfg["backfill_stop_min"] == 0 or now["bt"] - head["head_since_bt"] >= '
        'cfg["backfill_stop_min"] * 60: return ev  # check: backfill-rule2',
        "if False: return ev  # check: backfill-rule2"))
mutant("the head's clock restarts", BF + "Stop.test_head_since_kept_when_bumped", PY,
       ('head.setdefault("head_since_bt", now["bt"])  # check: head-since',
        'head["head_since_bt"] = now["bt"]  # check: head-since'))
mutant("the ETA is the latest sufficient end", BF + "Eta.test_eta_is_earliest_sufficient_end", PY,
       ('rest.sort(key=lambda x: ends[x["id"]])  # check: eta-order',  # 08ad D12 fix 2: eta_end
        'rest.sort(key=lambda x: ends[x["id"]], reverse=True)  # check: eta-order'))
mutant("a clean head backfilled past", BF + "Head.test_clean_head_no_backfill", PY,
       ('if kind not in BACKFILL_KINDS or head.get("clean"): return ev  # check: backfill-kinds',
        "if kind not in BACKFILL_KINDS: return ev  # check: backfill-kinds"))
BY = ('if h.get("backfill_for") == head["id"] and h.get("preemptible") and '
      'fits_without(st, reading, cfg, head, backfilled):  # check: backfill-yield')
mutant("a backfilled hold never asked with 11",
       BF + "Yield.test_backfilled_preemptible_gets_11_from_equal_head", PY,
       (BY, "if False:  # check: backfill-yield"))
mutant("a fresh backfill asked with 11 while blockers remain",
       BF + "Yield.test_fresh_backfill_not_asked_while_blockers_remain", PY,
       (BY, 'if h.get("backfill_for") == head["id"] and h.get("preemptible"):  '
            '# check: backfill-yield'))
mutant("an overrun raised at every write", BF + "Overrun.test_overran_flagged_once", PY,
       ('if not h.get("overran_notified"):  # check: backfill-overran-once',
        "if True:  # check: backfill-overran-once"))
mutant("no backfill", BF + "Grant.test_small_same_priority_ending_before_eta_granted", PY,
       ("ev += backfill(st, head, kind, use, U, passed, reading, cfg, now)  # check: backfill-call",
        "pass  # check: backfill-call"))
# --- D12 fix round 1
mutant("an exclusive head's backfill asked while others hold",
       BF + "Yield.test_exclusive_head_backfill_not_asked_while_others_hold", PY,
       ('if h.get("backfill_for") == head["id"] and head["mode"] == "exclusive" and '
        'len(backfilled) < len(st["holds"]): return 0  # check: backfill-yield-exclusive',
        "if False: return 0  # check: backfill-yield-exclusive"))
mutant("the ETA keeps the live U", BF + "Eta.test_eta_counts_unaccounted_memory_leaving_blind", PY,
       ("u = u_whatif_of(reading, holds, cfg, removed)  # check: eta-whatif",
        "u = memory_view(reading, holds, cfg)[0]  # check: eta-whatif"))  # the live U
mutant("the ETA keeps the live U, sighted",
       BF + "Eta.test_eta_counts_unaccounted_memory_leaving_sighted", PY,
       ("u = u_whatif_of(reading, holds, cfg, removed)  # check: eta-whatif",
        "u = memory_view(reading, holds, cfg)[0]  # check: eta-whatif"))  # the live U
mutant("a gated exclusive head waits as exclusive",
       BF + "Head.test_gated_exclusive_head_reason_is_the_gate", PY,
       ("if gate_count(holds, t):  # check: exclusive-gate", "if False:  # check: exclusive-gate"))
# --- D12 fix round 2
EY = ('if h.get("preemptible") and h.get("backfill_for") == head["id"]: return now["bt"]  '
      '# check: eta-yields')
mutant("a preemptible backfill counted to its end, exclusive head",
       BF + "Eta.test_preemptible_backfill_counts_as_leaving_now_exclusive", PY,
       (EY, 'if False: return now["bt"]  # check: eta-yields'))
mutant("a preemptible backfill counted to its end, shared head",
       BF + "Eta.test_preemptible_backfill_counts_as_leaving_now_shared", PY,
       (EY, 'if False: return now["bt"]  # check: eta-yields'))
# D4's low 12: the hold cap named as the head's reason
mutant("the hold cap unnamed", BF + "HoldsCap.test_cap_reason_for_a_head_that_fits_asks_no_one",
       PY, ('return "holds-cap", (f"the hold cap is reached ({HOLDS_MAX} holds): nothing more is "',
            'return "holds-cap", (f"no reason given: nothing more is "'))
mutant("backfill sentence cut", T + "Rules.test_backfill_stated", MD,
       ("A small job of the waiting head's priority may run ahead of it (backfill) when the head "
        "waits\n", ""))
# --- fix round 2 (b89c)
mutant("a link another user owns trusted", IN + "Inspect.test_link_owned_by_another_user_refused",
       PY, ("        if uid not in (os.getuid(), 0):\n            return (f\"the symlink",
            "        if False:\n            return (f\"the symlink"))
mutant("a #! name not ended at NUL", IN + "Inspect.test_interpreter_name_ends_at_nul", PY,
       ('line.find(b"\\t"), line.find(b"\\0"))', 'line.find(b"\\t"))'))
mutant("a read refused by more than the mode bits accepted",
       IN + "Inspect.test_a_read_refused_despite_the_mode_bits_is_refused", PY,
       ("        if err.errno == errno.EACCES and not mode_lets_read(info):",
        "        if err.errno == errno.EACCES:"))
mutant("status reads a run log by path", P + "RunLogsFolderLink.test_symlinked_runs_is_never_read",
       PY, ("        runs = runs_fd(d)  # a runs/ that is a symlink, not a folder, or not private: unread\n"
            "    except Fail:\n        return None\n    try:\n"
            "        fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,\n"
            "                     dir_fd=runs)\n    except OSError:\n        return None\n"
            "    finally:\n        os.close(runs)",
            "        runs = None\n    except Fail:\n        return None\n    try:\n"
            "        fd = os.open(os.path.join(d, RUNS, name), os.O_RDONLY | os.O_NONBLOCK\n"
            "                     | os.O_NOFOLLOW | os.O_CLOEXEC)\n    except OSError:\n"
            "        return None"))
mutant("every pid_file open error blamed on a symlink",
       IN + "Inspect.test_missing_pid_file_names_no_symlink", PY,
       ('if e.errno == errno.ELOOP else ")"', 'if True else ")"'))
mutant("init judges a second open, not the dir it set", E + "Init.test_init_judges_the_dir_it_opened",
       PY, ("        dfd = keep_dir(d, fd)  # refuses", "        dfd = dir_fd(d)  # refuses"))


def apply(root, file, pairs):
    p = root / file
    t = p.read_text(encoding="utf-8")
    for old, new in pairs:
        t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8")


def run_mutant(m, base):
    name, file, pairs, test = m
    root = Path(tempfile.mkdtemp(prefix="gs-mut-", dir=base)) / "gpu-sharing"
    shutil.copytree(PLUGIN, root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    apply(root, file, pairs)
    env = {k: v for k, v in os.environ.items()
           if k not in ("GPU_SHARE_SCRIPT", "PYTHONPATH") and not k.startswith("GS_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        p = subprocess.run([sys.executable, "-m", "unittest", test],
                           cwd=root / "skills/gpu-sharing/scripts/tests", env=env,
                           capture_output=True, text=True, timeout=60)
        return name, p.returncode, p.stderr
    except subprocess.TimeoutExpired:
        return name, "timeout", ""


class Anchors(unittest.TestCase):
    def test_each_old_string_occurs_once(self):
        for name, file, pairs, test in M:
            t = (PLUGIN / file).read_text(encoding="utf-8")
            for old, _ in pairs:
                with self.subTest(mutant=name):
                    self.assertEqual(t.count(old), 1, old)


class Mutants(unittest.TestCase):
    def test_every_mutant_is_caught(self):
        base = tempfile.mkdtemp(prefix="gs-mutants-")
        self.addCleanup(shutil.rmtree, base, True)
        jobs = max(1, int(os.environ.get("GS_MUTANT_JOBS", "6")))
        with ThreadPoolExecutor(jobs) as pool:
            results = list(pool.map(lambda m: run_mutant(m, base), M))
        for name, code, err in results:
            with self.subTest(mutant=name):
                self.assertNotEqual(code, 0, f"mutant survived: {name}")
                for broken in ("SyntaxError", "ImportError", "ModuleNotFoundError",
                               "NameError"):
                    self.assertNotIn(broken, err, f"mutant {name} broke the import, not the check")
                if code != "timeout":
                    self.assertIn("Ran 1 test", err, f"mutant {name}: its test did not run")


if __name__ == "__main__":
    unittest.main()
