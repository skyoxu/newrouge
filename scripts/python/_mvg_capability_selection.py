"""Coordinate three admitted increments against one immutable selected prefix."""
from __future__ import annotations

import concurrent.futures
from copy import deepcopy
import os
import random
import shutil
import threading
import time
from pathlib import Path

from _planning_skill_common import atomic_json, canonical_sha, file_sha, load_json, parse_model_json, repo_path
from _mvg_capability_generation import capability_scopes, seed_proposal, generate_append, admission_proof
import _mvg_capability_checkpoint as selected_checkpoint
from _mvg_capability_append import RunBudgetExhausted, SlicePauseRequested

STRATEGY = "capability-local-selection.v1"


def resolve_3b_max_workers(explicit: int | None = None) -> int:
    """Resolve bounded worker concurrency (1..8), defaulting to 1 when unset."""
    if explicit is not None:
        if type(explicit) is not int or explicit < 1 or explicit > 8:
            raise ValueError("invalid_max_workers")
        return explicit
    raw = os.environ.get("NEWROGUE_3B_MAX_WORKERS", "").strip()
    if not raw:
        return 1
    if not (raw.isascii() and raw.isdigit()):
        raise ValueError("invalid_max_workers")
    value = int(raw)
    if value < 1 or value > 8:
        raise ValueError("invalid_max_workers")
    return value


def _selector_recovery_active(state):
    epoch = state.get("b_route_execution_transition") or {}
    if state.get("b_route_selector_recovery") or epoch.get("schema_version") == "newrouge.b-route-selector-source-epoch.v1":
        from _b_route_selector_recovery import is_selector_recovery
        return is_selector_recovery(state)
    return False


def _monotonic():
    return time.monotonic()


def remaining_time(state, label=None):
    """Adapt only Capability's original active-time pools; MVG has none."""
    from _b_route_planning_runtime import descriptor
    desc = descriptor(state)
    if desc["planner"] != "capabilities":
        return None
    calls = state.get("capability_selection", {}).get("calls", [])
    def activity(rows):
        import math
        total = 0
        for row in rows:
            elapsed = (row.get("outcome") or {}).get("active_elapsed_seconds")
            if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
                elapsed = row.get("request_identity", {}).get("timeout_sec", 0)
            total += elapsed
        return total
    limits = desc["limits"]
    remaining = limits["total_budget_sec"] - activity(calls)
    if label is not None:
        info = state.get("runner_configuration", {}).get("backend_info", {})
        allowance = limits["candidate_budget_sec"] + (limits["synthesis_budget_sec"]
            if info.get("supports_synthesis_budget") is True else 0)
        remaining = min(remaining, allowance - activity([row for row in calls if row.get("candidate") == label]))
    return remaining


def funded_timeout(state, label, request, *, deadline_remaining=None):
    """Fund the actual invocation before reserving it; never round time up."""
    from _b_route_planning_runtime import descriptor
    desc = descriptor(state)
    requested = request["requested_timeout_sec"]
    if desc["planner"] == "capabilities" and request.get("synthesis"):
        info = state.get("runner_configuration", {}).get("backend_info", {})
        if info.get("supports_synthesis_budget") is True:
            requested = desc["limits"]["synthesis_budget_sec"]
    bounds = [requested]
    remaining = remaining_time(state, label)
    if remaining is not None:
        bounds.append(remaining)
    if deadline_remaining is not None:
        bounds.append(deadline_remaining)
    funded = int(min(bounds))
    if funded < 1:
        raise RunBudgetExhausted("b_route_active_time_cannot_fund_invocation")
    return funded


def campaign_preflight(state, used):
    """Retain prior liabilities and a complete successor before every reserve."""
    funding = state.get("b_route_campaign_funding")
    if funding is None:
        return
    if (set(funding) != {"schema_version", "paid_or_unknown_before_run", "campaign_limit", "subsequent_full_reservation", "maximum_native_charges", "released"}
            or funding["schema_version"] != "newrouge.story25-native-funding.v1"
            or any(type(funding[key]) is not int for key in funding if key != "schema_version")
            or funding["campaign_limit"] != 290 or funding["released"] != 0
            or funding["paid_or_unknown_before_run"] < 55 or funding["subsequent_full_reservation"] < 0
            or funding["maximum_native_charges"] != funding["campaign_limit"] - funding["paid_or_unknown_before_run"] - funding["subsequent_full_reservation"]):
        raise ValueError("b_route_campaign_funding_changed")
    if used >= funding["maximum_native_charges"]:
        raise RunBudgetExhausted("b_route_campaign_cannot_fund_complete_successor")


def candidate_labels(state):
    from _b_route_planning_runtime import enabled, labels
    if enabled(state):
        return labels(state)
    import plan_mvg as pm
    return pm.MVG_CANDIDATE_LABELS


def alias_keys(state):
    return tuple("ABC"[:len(candidate_labels(state))])


def selection_errors(state, selection, **kwargs):
    from _b_route_planning_runtime import enabled, selection_errors as check
    if enabled(state):
        return check(state, selection)
    import plan_mvg as pm
    return pm.validate_mvg_selection(selection, **kwargs)



def generation(state):
    value = state.get("capability_selection", {}).get("generation", 1)
    if type(value) is not int or value < 1:
        raise ValueError("capability_selection_generation_invalid")
    return value


def candidate_root(run_dir, label, attempt):
    root = run_dir / "candidates" / label
    return root if attempt == 1 else root / f"generation-{attempt}"


def scope_workspace(run_dir, label, index, attempt, execution=1):
    path = candidate_root(run_dir, label, attempt) / f"scope-{index + 1}"
    return path if execution == 1 else path / f"execution-{execution}"


def frozen_scopes(state, prepared):
    from _b_route_planning_runtime import enabled, scopes
    if enabled(state):
        return scopes(state, prepared)
    statuses = {str(row["id"]): str(row.get("status", "")).lower()
                for row in load_json(prepared / "task-master.json", {}).get("master", {}).get("tasks", [])}
    return capability_scopes(load_json(prepared / "capabilities.v1.json", {}),
        load_json(prepared / "semantic-requirements.v1.json", {}), state.get("planning_scope"), statuses, prepared=prepared)


def _artifact(run_dir, relative, expected):
    path = repo_path(run_dir, str(relative))
    if not path.is_relative_to(run_dir.resolve()) or not expected or not path.is_file() or file_sha(path) != expected:
        raise ValueError("capability_selection_artifact_identity_changed:" + str(relative))
    return path


def candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission, *, check_originals=True):
    """Recheck every selected predecessor and the current admitted increment."""
    if _selector_recovery_active(state):
        from _b_route_selector_recovery import retained_candidate_artifacts
        return retained_candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix,
                                            admission, check_originals=check_originals)
    import plan_mvg as pm
    from _mvg_planning_review import review_execution_errors
    if admission.get("status") != "admitted":
        raise ValueError("capability_selection_candidate_not_admitted")
    label = str(admission.get("candidate") or "")
    if label not in set(candidate_labels(state)):
        raise ValueError("capability_selection_candidate_label_invalid")
    workspace = repo_path(run_dir, admission["workspace"])
    attempt = admission.get("generation", 1)
    if type(attempt) is not int or not 1 <= attempt <= generation(state):
        raise ValueError("capability_selection_candidate_generation_invalid")
    execution_number = admission.get("execution", 1)
    if type(execution_number) is not int or execution_number < 1:
        raise ValueError("capability_selection_candidate_execution_invalid")
    if workspace != scope_workspace(run_dir, label, index, attempt, execution_number).resolve():
        raise ValueError("capability_selection_candidate_workspace_binding_invalid")
    if admission.get("lineage") != f"{label}-r{attempt}":
        raise ValueError("capability_selection_candidate_lineage_invalid")
    pm._validate_input_freshness(root, workspace, state, check_originals=check_originals)
    proposal_path = _artifact(run_dir, admission["proposal_path"], admission["proposal_sha256"])
    proof_path = _artifact(run_dir, admission["proof_path"], admission["proof_sha256"])
    execution_path = _artifact(run_dir, admission["execution_path"], admission["execution_sha256"])
    if any(not path.is_relative_to(workspace) for path in (proposal_path, proof_path, execution_path)):
        raise ValueError("capability_selection_candidate_workspace_changed")
    proposal, proof, execution = (load_json(path, {}) for path in (proposal_path, proof_path, execution_path))
    from _mvg_global_audit import reopen_context
    records_list = proof.get("records")
    if not isinstance(records_list, list) or not records_list:
        raise ValueError("capability_selection_candidate_prefix_changed")
    if records_list[-1].get("proof", {}).get("reopen_context") != reopen_context(state, scopes[index], attempt):
        raise ValueError("capability_selection_candidate_reopen_context_changed")
    if (records_list[:-1] != prefix or proof.get("scopes") != scopes[:index + 1]
            or records_list[-1].get("base_sha256") != canonical_sha(accepted)):
        raise ValueError("capability_selection_candidate_prefix_changed")
    errors = pm.candidate_admission_errors(root, state, proposal, proof,
        append_requirement_ids=set(scopes[index]["cumulative_requirement_ids"]), check_originals=check_originals)
    errors += review_execution_errors(state, proposal, execution, proof)
    if state.get("input_stage") == "3b":
        from _b_route_planning_runtime import verify_proof_reservations
        verify_proof_reservations(root, state, proof, admission=admission)
    if errors:
        raise ValueError("capability_selection_candidate_proof_invalid:" + str(errors))
    local_ledger = load_json(workspace / "capability-append/append-ledger.json", {})
    calls = state["capability_selection"].get("calls", [])
    expected_calls = sum(row.get("candidate") == label and row.get("capability_id") == scopes[index]["capability_id"]
                         and row.get("generation", 1) == attempt
                         and row.get("execution", 1) == execution_number
                         for row in calls)
    if (type(admission.get("total_invocations")) is not int
            or admission["total_invocations"] != execution.get("total_invocations")
            or admission["total_invocations"] != local_ledger.get("total_invocations")
            or admission["total_invocations"] != expected_calls
            or local_ledger.get("records") != proof.get("records", [])[-1:]):
        raise ValueError("capability_selection_candidate_execution_totals_changed")
    return proposal, proof, execution


def selection_identity(state, scope, index, base, admissions, aliases):
    return {"schema_version": "newrouge.mvg-capability-selection-input.v1",
        **({"runtime_identity": state["runtime_identity"], "epoch": state.get("recovery", {}).get("epoch")}
            if state.get("input_stage") == "3b" else {}),
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "run_id": state["run_id"], "capability_id": scope["capability_id"],
        "scope_sha256": canonical_sha(scope), "order_index": index, "base_sha256": canonical_sha(base),
        "candidates": {alias: {key: admissions[label][key] for key in
            ("lineage", "proposal_sha256", "proof_sha256", "execution_sha256")}
            for alias, label in aliases.items()}}


def _selected_step(root, run_dir, state, scopes, index, base, prefix, step, *, check_originals=True):
    import plan_mvg as pm
    if step.get("kind") == "adoption":
        from _mvg_capability_append import merge_append
        from _mvg_capability_recovery import verify_adoption_record
        record = step["record"]
        if scopes[index].get("unit_kind") == "governed_planning_closure":
            from _b_route_completed_reuse import replay_delta
            proposal = replay_delta(root, state, run_dir / "analysis-input", base, record["delta"], scopes[index],
                check_originals=check_originals)
        else:
            proposal = merge_append(base, record["delta"], scopes[index])
        verify_adoption_record(root, state, run_dir / "analysis-input", scopes[index], base,
            proposal, record, check_originals=check_originals)
        if (record.get("scope") != scopes[index] or record.get("base_sha256") != canonical_sha(base)
                or record.get("proposal_sha256") != canonical_sha(proposal)
                or record.get("record_sha256") != canonical_sha({key: value for key, value in record.items()
                    if key != "record_sha256"}) or step.get("proposal_sha256") != canonical_sha(proposal)
                or step.get("receipt_path") != record["adoption"]["path"]
                or step.get("receipt_sha256") != record["adoption"]["sha256"]):
            raise ValueError("adoption_selected_record_changed")
        return proposal, record
    aliases = step["aliases"]
    if set(aliases) != set(alias_keys(state)) or set(aliases.values()) != set(candidate_labels(state)):
        raise ValueError("capability_selection_aliases_changed")
    proposals = {}
    proofs = {}
    for label in candidate_labels(state):
        if step["admissions"][label].get("candidate") != label:
            raise ValueError("capability_selection_candidate_slot_changed")
        proposals[label], proofs[label], _ = candidate_artifacts(
            root, run_dir, state, scopes, index, base, prefix, step["admissions"][label], check_originals=check_originals)
    identity = selection_identity(state, scopes[index], index, base, step["admissions"], aliases)
    if identity != step.get("input_identity") or canonical_sha(identity) != step.get("input_sha256"):
        raise ValueError("capability_selection_input_identity_changed")
    output = _artifact(run_dir, step["selection_path"], step["selection_sha256"])
    receipt_path = _artifact(run_dir, step["receipt_path"], step["receipt_sha256"])
    comparison_workspace = receipt_path.parent
    pm._validate_input_freshness(root, comparison_workspace, state, check_originals=check_originals)
    if load_json(comparison_workspace / "accepted-seed.json", None) != base:
        raise ValueError("capability_selection_comparison_seed_changed")
    for alias, label in aliases.items():
        if load_json(comparison_workspace / f"{alias}.json", None) != proposals[label]:
            raise ValueError("capability_selection_comparison_candidate_changed")
    selection, receipt = load_json(output, {}), load_json(receipt_path, {})
    errors = selection_errors(state, selection, candidate_labels=set(candidate_labels(state)),
        incumbent_present=False, alias_mapping=aliases, viable_labels=set(candidate_labels(state)))
    errors += pm.validate_selection_execution_receipt(state, selection, receipt,
        selection_input_sha256=canonical_sha(identity), output_sha256=file_sha(output),
        expected_attempt=step["attempt"])
    if state.get("input_stage") != "3b" and (receipt.get("runner_receipt") or {}).get("output_sha256") != file_sha(output):
        errors.append("capability_selection_runner_output_changed")
    from _b_route_planning_runtime import enabled, verify_call
    if enabled(state):
        from _b_route_planning_runtime import verify_selector_reservation
        verify_selector_reservation(run_dir, state, scopes[index], index, step, receipt, comparison_workspace, output,
            check_originals=check_originals)
        if canonical_sha(verify_call(receipt["execution_binding"])) != canonical_sha(selection):
            errors.append("b_route_selector_execution_changed")
    label = aliases.get(selection.get("selected"))
    if errors or label != step.get("selected_candidate"):
        raise ValueError("capability_selection_receipt_invalid:" + str(errors))
    record = proofs[label]["records"][-1]
    if step.get("record") != record or step.get("proposal_sha256") != canonical_sha(proposals[label]):
        raise ValueError("capability_selection_selected_record_changed")
    return proposals[label], record


def verified_prefix(root, run_dir, state, *, verify_history=True, recover_counters=True, check_originals=True):
    """Return frozen scope, selected proposal and records without model dispatch."""
    import plan_mvg as pm
    pm._validate_input_freshness(root, run_dir, state, check_originals=check_originals)
    scopes = frozen_scopes(state, run_dir / "analysis-input")
    seed = seed_proposal(state, run_dir / "analysis-input")
    ledger = state.get("capability_selection") or {}
    if check_originals and state.get("recovery"):
        from _mvg_capability_recovery import assert_active_chain
        assert_active_chain(root, state, run_dir)
    from _mvg_global_audit import verify_reopen_history
    if verify_history:
        verify_reopen_history(root, run_dir, state, check_originals=check_originals)
    binding = canonical_sha({"strategy": STRATEGY, "scopes": scopes, "seed": seed})
    if ledger.get("binding") != binding or ledger.get("order") != [scope["capability_id"] for scope in scopes]:
        raise ValueError("capability_selection_frozen_scope_changed")
    calls = ledger.get("calls", [])
    total = ledger.get("total_invocations")
    costs = ledger.get("lineage_invocations", {})
    if (type(total) is not int or total != len(calls)
            or [row.get("number") for row in calls] != list(range(1, total + 1))
            or set(costs) != set(candidate_labels(state))
            or any(type(costs[label]) is not int or costs[label] != sum(
                row.get("candidate") == label for row in calls) or not 0 <= costs[label] <= 64
                for label in candidate_labels(state))):
        raise ValueError("capability_selection_invocation_accounting_changed")
    if "mvg.run_invocation_limit_source" in state:
        if total > state["mvg.run_invocation_limit"]:
            raise ValueError("capability_selection_run_budget_changed")
        for row in calls:
            if (row.get("reservation_id") != state["run_id"] + ":dispatch:" + str(row["number"])
                    or row.get("run_id") != state["run_id"] or not row.get("reserved_at_utc")
                    or not isinstance(row.get("request_identity"), dict)
                    or type(row.get("generation", 1)) is not int
                    or not 1 <= row.get("generation", 1) <= generation(state)
                    or row.get("lineage") != (f"{row['candidate']}-r{row.get('generation', 1)}" if row.get("candidate") else None)):
                raise ValueError("capability_selection_reservation_identity_changed")
    from _mvg_capability_generation import verify_dispatch_receipts
    if _selector_recovery_active(state):
        from _b_route_selector_recovery import verify_retained_dispatches
        verify_retained_dispatches(root, run_dir, state)
    else:
        verify_dispatch_receipts(run_dir, calls, state=state, check_originals=check_originals)
    from _b_route_planning_runtime import enabled, verify_reservations
    if enabled(state):
        verify_reservations(run_dir, state)
    for attempt in range(1, generation(state) + 1):
      for label in candidate_labels(state):
        if not check_originals:
            continue  # Live lineage counters may include later committed scopes.
        charged = [row for row in calls if row.get("candidate") == label and row.get("generation", 1) == attempt]
        counter_path = candidate_root(run_dir, label, attempt) / "lineage-execution.json"
        if counter_path.is_file():
            counter = load_json(counter_path, {})
            count = counter.get("model_invocation_count")
            if (type(count) is not int or count > len(charged)
                    or counter.get("candidate") != label or counter.get("lineage") != f"{label}-r{attempt}"):
                raise ValueError("capability_selection_lineage_budget_changed")
            if "mvg.run_invocation_limit_source" in state and counter.get("reservation_ids") != [
                    row["reservation_id"] for row in charged][:count]:
                raise ValueError("capability_selection_lineage_reservations_changed")
            if count < len(charged):
                if not recover_counters:
                    raise ValueError("capability_selection_historical_counter_incomplete")
                atomic_json(counter_path, {"candidate": label, "lineage": f"{label}-r{attempt}",
                    "model_invocation_count": len(charged), "recovered_reserved_invocations": len(charged) - count,
                    "reservation_ids": [row.get("reservation_id") for row in charged]})
        elif charged:
            if not recover_counters:
                raise ValueError("capability_selection_historical_counter_missing")
            atomic_json(counter_path, {"candidate": label, "lineage": f"{label}-r{attempt}",
                "model_invocation_count": len(charged), "recovered_reserved_invocations": len(charged),
                "reservation_ids": [row.get("reservation_id") for row in charged]})
    selected = ledger.get("selected", [])
    if not isinstance(selected, list) or len(selected) > len(scopes):
        raise ValueError("capability_selection_prefix_length_invalid")
    accepted, records = deepcopy(seed), []
    predecessor = None
    for index, step in enumerate(selected):
        base = accepted
        try:
            accepted, record = _selected_step(root, run_dir, state, scopes, index, accepted, records, step,
                                               check_originals=check_originals)
            if selected_checkpoint.enabled(state):
                accepted = selected_checkpoint.verify_checkpoint(run_dir, state, scopes[index]["capability_id"],
                    index, base, accepted, step, predecessor)
                predecessor = step["checkpoint"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if selected_checkpoint.enabled(state):
                selected_checkpoint.record_failure(run_dir, state, step, exc,
                    expected={"checkpoint": step.get("checkpoint"), "base_sha256": canonical_sha(base)},
                    actual={"selection": step, "predecessor": predecessor}, hash_subject="selected_step_binding")
            raise
        records.append(record)
    if selected_checkpoint.enabled(state) and ("checkpoint_head" not in ledger
            or canonical_sha(ledger["checkpoint_head"]) != canonical_sha(predecessor)):
        exc = ValueError("checkpoint_head_changed")
        selected_checkpoint.record_failure(run_dir, state, selected[-1] if selected else {}, exc,
            expected=predecessor, actual=ledger.get("checkpoint_head"), hash_subject="checkpoint_head")
        raise exc
    if ledger.get("accepted_sha256") != canonical_sha(accepted):
        exc = ValueError("capability_selection_accepted_base_changed")
        if selected_checkpoint.enabled(state):
            selected_checkpoint.record_failure(run_dir, state, selected[-1] if selected else {}, exc,
                expected=canonical_sha(accepted),
                actual=ledger.get("accepted_sha256"), hash_subject="accepted_projection_hash")
        raise exc
    current = ledger.get("current")
    if current is not None and (len(selected) >= len(scopes)
            or current.get("order_index") != len(selected)
            or current.get("capability_id") != scopes[len(selected)]["capability_id"]
            or current.get("base_sha256") != canonical_sha(accepted)):
        raise ValueError("capability_selection_current_scope_changed")
    if current is not None:
        execution = current.get("execution", 1)
        if type(execution) is not int or execution < 1:
            raise ValueError("capability_selection_current_execution_invalid")
        for label in candidate_labels(state):
            local_path = scope_workspace(run_dir, label, len(selected), generation(state), execution) / "capability-append/append-ledger.json"
            local = load_json(local_path, None)
            if local is None:
                continue
            charged = [row for row in calls if row.get("candidate") == label
                       and row.get("capability_id") == current["capability_id"]
                       and row.get("generation", 1) == generation(state)
                       and row.get("execution", 1) == execution]
            count = local.get("total_invocations")
            if type(count) is not int or count > len(charged):
                raise ValueError("capability_selection_worker_budget_changed")
            if "mvg.run_invocation_limit_source" in state and [row.get("reservation_id") for row in local.get("calls", [])] != [
                    row["reservation_id"] for row in charged[:count]]:
                raise ValueError("capability_selection_worker_reservations_changed")
            if count < len(charged):
                if not recover_counters:
                    raise ValueError("capability_selection_historical_worker_incomplete")
                if local.get("status") == "admitted" or local.get("records"):
                    raise ValueError("capability_selection_admitted_worker_budget_changed")
                # The host reservation precedes the worker journal. Recover its
                # consumed slots while retaining issue attempts and accepted
                # state, so interruptions never refund a repair opportunity.
                local.setdefault("interrupted_reservations", []).append({"from": count,
                    "through": len(charged), "calls": deepcopy(charged[count:])})
                local["total_invocations"] = len(charged)
                pending = local.get("current") or {}
                for row in charged[count:]:
                    local.setdefault("calls", []).append({"number": len(local.get("calls", [])) + 1,
                        "phase": row["phase"], "capability_id": current["capability_id"],
                        "context": pending.get("context", 1), "interrupted": True,
                        "reservation_id": row.get("reservation_id")})
                atomic_json(local_path, local)
    if current is not None and current.get("input_sha256") is not None:
        aliases = current.get("aliases") or {}
        if (set(aliases) != set(alias_keys(state))
                or set(aliases.values()) != set(candidate_labels(state))
                or set(current.get("admissions", {})) != set(candidate_labels(state))):
            raise ValueError("capability_selection_current_candidates_changed")
        identity = selection_identity(state, scopes[len(selected)], len(selected), accepted,
                                      current["admissions"], aliases)
        if current.get("input_identity") != identity or current["input_sha256"] != canonical_sha(identity):
            raise ValueError("capability_selection_current_input_changed")
        for attempt in current.get("selection_attempts", []):
            if attempt.get("status") == "completed":
                _selected_step(root, run_dir, state, scopes, len(selected), accepted, records, attempt,
                    check_originals=check_originals)
    return scopes, accepted, records


def valid_current_candidates(root, run_dir, state):
    import plan_mvg as pm
    scopes, accepted, prefix = verified_prefix(root, run_dir, state)
    ledger = state["capability_selection"]
    current = ledger.get("current")
    if current is None:
        if len(prefix) == len(scopes) and state.get("selection_status") == "selected":
            verify_published_chain(root, run_dir, state)
            return list(candidate_labels(state))
        return []
    valid = []
    for label, admission in current.get("admissions", {}).items():
        if label not in candidate_labels(state) or admission.get("status") != "admitted":
            continue
        if admission.get("candidate") != label:
            raise ValueError("capability_selection_candidate_slot_changed")
        candidate_artifacts(root, run_dir, state, scopes, len(prefix), accepted, prefix, admission)
        valid.append(label)
    return sorted(valid)


def recovery_available(root, run_dir, state):
    """Terminal budgets never reuse a Knowledge run; valid prefixes can resume."""
    if state.get("capability_selection", {}).get("terminal") is True:
        return False
    _, _, prefix = verified_prefix(root, run_dir, state)
    current = state["capability_selection"].get("current") or {}
    candidates = valid_current_candidates(root, run_dir, state)
    return bool(prefix or candidates or any(row.get("retryable") is True
        for row in current.get("admissions", {}).values()))


def verify_published_chain(root, run_dir, state, *, verified=None, proposal=None, check_originals=True):
    """Require the selected prefix and published proof to describe one chain."""
    import plan_mvg as pm
    from _mvg_planning_review import review_execution_errors
    scopes, accepted, records = verified if verified is not None else verified_prefix(
        root, run_dir, state, check_originals=check_originals)
    published = load_json(run_dir / "proposal.json", {}) if proposal is None else proposal
    if len(records) != len(scopes) or published != accepted:
        raise ValueError("capability_selection_published_proposal_changed")
    selected = state.get("selected_admission_review") or {}
    paths = []
    for key, name in (("proof", "path"), ("execution", "execution_path")):
        path = repo_path(root, selected.get(name, ""))
        if (not path.is_relative_to(run_dir.resolve()) or not path.is_file()
                or file_sha(path) != selected.get(key + "_sha256")):
            raise ValueError("capability_selection_published_proof_changed")
        paths.append(path)
    proof, execution = (load_json(path, {}) for path in paths)
    expected_proof = admission_proof(state, seed_proposal(state, run_dir / "analysis-input"), scopes, records, accepted)
    errors = pm.candidate_admission_errors(root, state, accepted, proof, check_originals=check_originals)
    errors += review_execution_errors(state, accepted, execution, proof)
    totals = {}
    for step in state["capability_selection"]["selected"]:
        if step.get("kind") == "adoption":
            continue
        label = step["selected_candidate"]
        totals[label] = totals.get(label, 0) + step["admissions"][label]["total_invocations"]
    if execution.get("lineage_invocations") != totals or execution.get("total_invocations") != sum(totals.values()):
        errors.append("capability_selection_execution_aggregate_invalid")
    if proof != expected_proof or errors or selected.get("proposal_sha256") != canonical_sha(accepted):
        raise ValueError("capability_selection_published_chain_invalid:" + str(errors))


def scope_cost_budget(phase, *, remaining_run, remaining_lineage, remaining_candidates,
                      known_evidence_calls, future_scopes):
    """Only the current accepted base can establish a hard call lower bound."""
    own_review = 1 if phase == "inspect" else 0
    return {"remaining": {"run": remaining_run, "lineage": remaining_lineage},
        "future": {"run": own_review + (2 + known_evidence_calls) * remaining_candidates,
            "lineage": own_review}, "selector_calls": 1,
        "unknown_future_scope_estimate": {"run": 7 * future_scopes, "lineage": 2 * future_scopes}}


def selector_cost_preflight(path, *, remaining_run, lineage_invocations, future_scopes, state=None):
    """Future bases may permit zero-call adoption; recheck on entering each scope."""
    import plan_mvg as pm
    from _mvg_capability_generation import stage_cost_preflight
    if set(lineage_invocations) != set(candidate_labels(state) if state is not None else pm.MVG_CANDIDATE_LABELS):
        raise ValueError("mvg_selector_lineage_budget_missing")
    return stage_cost_preflight(path, phase="selection", evidence_calls=0,
        remaining={"run": remaining_run,
            "lineage": min(pm.MVG_CANDIDATE_INVOCATION_LIMIT - count for count in lineage_invocations.values())},
        future={"run": 0, "lineage": 0}, selector_calls=0,
        unknown_future_scope_estimate={"run": 7 * future_scopes, "lineage": 2 * future_scopes})


def generate_selected_capabilities(
    root,
    run_dir,
    state,
    *,
    backend,
    invoke_factory,
    selector_factory,
    worker_config=None,
    max_new_dispatches=None,
    pause_after_sec=None,
    max_workers=None,
):
    disk = load_json(run_dir / "run.json", None)
    if isinstance(disk, dict) and disk != state:
        raise ValueError("capability_coordinator_state_changed")
    return _generate_selected_capabilities(
        root,
        run_dir,
        state,
        backend=backend,
        invoke_factory=invoke_factory,
        selector_factory=selector_factory,
        worker_config=worker_config,
        max_new_dispatches=max_new_dispatches,
        pause_after_sec=pause_after_sec,
        max_workers=max_workers,
    )


select_capabilities = generate_selected_capabilities


def _generate_selected_capabilities(
    root,
    run_dir,
    state,
    *,
    backend,
    invoke_factory,
    selector_factory,
    worker_config=None,
    max_new_dispatches=None,
    pause_after_sec=None,
    max_workers=None,
):
    import plan_mvg as pm
    from _b_route_planning_runtime import enabled as is_3b
    effective_workers = resolve_3b_max_workers(max_workers)
    if is_3b(state) and state.get("selection_status") == "selected":
        verified = verified_prefix(root, run_dir, state, recover_counters=False)
        verify_published_chain(root, run_dir, state, verified=verified)
        return {"run_id": state["run_id"], "proposal_sha256": file_sha(run_dir / "proposal.json"),
            "selected": state["selected_candidate"], "candidate_count": len(candidate_labels(state)), "capability_count": len(verified[0])}
    scopes = frozen_scopes(state, run_dir / "analysis-input")
    seed = seed_proposal(state, run_dir / "analysis-input")
    ledger = state.setdefault("capability_selection", {
        "binding": canonical_sha({"strategy": STRATEGY, "scopes": scopes, "seed": seed}),
        "order": [scope["capability_id"] for scope in scopes], "selected": [],
        "accepted_sha256": canonical_sha(seed), "current": None, "total_invocations": 0,
        "lineage_invocations": {label: 0 for label in candidate_labels(state)}})
    if selected_checkpoint.enabled(state) and not ledger["selected"]:
        ledger.setdefault("checkpoint_head", None)
    from _mvg_capability_recovery import bind_epoch, assert_epoch, register_committed, try_adopt
    if selected_checkpoint.enabled(state):
        bind_epoch(root, state)

    started = _monotonic()
    initial_active = state.get("active_elapsed_seconds", 0)
    candidate_deadlines = {}
    slice_dispatches = [0]
    coord_lock = threading.RLock()

    def slice_exhausted():
        with coord_lock:
            if not is_3b(state):
                return False
            if max_new_dispatches is not None and slice_dispatches[0] >= max_new_dispatches:
                return True
            if pause_after_sec is not None and (_monotonic() - started) >= pause_after_sec:
                return True
            return False

    def persist():
        with coord_lock:
            if is_3b(state):
                state["active_elapsed_seconds"] = initial_active + _monotonic() - started
            if state.get("recovery"):
                assert_epoch(root, state)
            atomic_json(run_dir / "run.json", state)
            try:
                execution = load_json(run_dir / "model-execution.json", {})
            except (OSError, ValueError, UnicodeError) as exc:
                execution = {"previous_receipt_error": pm._compact_exception_message(exc)}
            if not isinstance(execution, dict):
                execution = {"previous_receipt_error": "model-execution.json was not an object"}
            execution.update({
                "schema_version": "newrouge.mvg-planning-model-execution.v1", "backend": backend,
                "strategy": STRATEGY, "capability_selection": ledger,
                "candidate_attempts": state.get("candidate_attempts", {}),
                "selection_status": state.get("selection_status", "pending"),
                "selection_error": state.get("selection_block_reason"),
                "total_invocations": ledger["total_invocations"],
                "lineage_invocations": ledger["lineage_invocations"]})
            execution["dispatch_receipts"] = [load_json(run_dir / "dispatch-receipts" /
                f"dispatch-{row['number']}.json", row) for row in ledger.get("calls", [])]
            atomic_json(run_dir / "model-execution.json", execution)

    def reserve(phase, label=None, request_identity=None, publish=None):
        with coord_lock:
            if _selector_recovery_active(state) and (phase != "selection" or label is not None):
                raise ValueError("b_route_selector_recovery_no_candidate_dispatch")
            # Atomic slice-limit re-check under coord_lock: concurrent candidates can never
            # obtain a reservation (or increment slice_dispatches) past max_new_dispatches.
            if slice_exhausted():
                raise SlicePauseRequested("b_route_slice_pause_requested")
            request = deepcopy(request_identity)
            if is_3b(state):
                if not isinstance(request, dict):
                    raise ValueError("b_route_dispatch_request_identity_required")
                request["timeout_sec"] = funded_timeout(state, label, request, deadline_remaining=
                    candidate_deadlines[label] - _monotonic() if label in candidate_deadlines else None)
                if phase == "selection":
                    request["selection_input_sha256"] = ledger["current"]["input_sha256"]
                request["request_sha256"] = canonical_sha({k: v for k, v in request.items() if k != "request_sha256"})
            limit = state.get("mvg.run_invocation_limit", 192)
            campaign_preflight(state, ledger["total_invocations"])
            if type(limit) is not int or limit <= 0:
                raise ValueError("mvg_run_invocation_limit_invalid")
            if ledger["total_invocations"] >= limit:
                raise RunBudgetExhausted("run_blocked_budget_exhausted")
            if label is not None and ledger["lineage_invocations"][label] >= 64:
                from _mvg_capability_append import AppendBudgetExhausted
                raise AppendBudgetExhausted("capability_append_invocation_budget_exhausted")
            next_number = ledger["total_invocations"] + 1
            receipt = {"number": next_number, "phase": phase, "candidate": label,
                "capability_id": ledger["current"]["capability_id"], "run_id": state["run_id"],
                "lineage": f"{label}-r{generation(state)}" if label else None,
                "generation": generation(state),
                "execution": (ledger.get("current") or {}).get("execution", 1),
                "reservation_id": state["run_id"] + ":dispatch:" + str(next_number),
                "reserved_at_utc": pm.now(), "status": "reserved"}
            if request_identity is not None:
                receipt["request_identity"] = request
            if _selector_recovery_active(state):
                from _b_route_selector_recovery import authorize_selector_reservation
                authorize_selector_reservation(root, state, phase=phase, candidate=label,
                    request_identity=request, reservation=receipt)
            ledger["total_invocations"] = next_number
            slice_dispatches[0] += 1
            if label is not None:
                ledger["lineage_invocations"][label] += 1
            ledger.setdefault("calls", []).append(receipt)
            if publish is not None:
                publish(receipt)
            persist()
            if label is not None:
                charged = [row for row in ledger["calls"] if row.get("candidate") == label
                           and row.get("generation", 1) == generation(state)]
                atomic_json(candidate_root(run_dir, label, generation(state)) / "lineage-execution.json", {
                    "candidate": label, "lineage": f"{label}-r{generation(state)}",
                    "model_invocation_count": len(charged),
                    "reservation_ids": [row.get("reservation_id") for row in charged]})
            return deepcopy(receipt)

    def reserve_replacement(label, *, context, issue):
        with coord_lock:
            from _b_route_planning_runtime import replacement_reservation
            value = replacement_reservation(state, label, context, issue)
            persist()
            return value

    def publish_outcome(reservation_id, outcome):
        with coord_lock:
            matches = [row for row in ledger.get("calls", []) if row["reservation_id"] == reservation_id]
            if len(matches) != 1 or matches[0].get("outcome") is not None:
                raise ValueError("worker_outcome_reservation_changed")
            row = matches[0]
            row["outcome"] = deepcopy(outcome)
            persist()
            atomic_json(run_dir / "dispatch-receipts" / f"dispatch-{row['number']}.json",
                {**{key: value for key, value in row.items() if key != "outcome"}, **outcome})
            return True

    try:
        # A new execution restores only selected commit points. Keep all old
        # candidate/repair/ranking files and charges as immutable audit.
        # The checkpoint protocol owns worker interruption recovery for new
        # runs.  A legacy run has no hash-bound checkpoint and must retain its
        # persisted current prefix so the historical resume path can replay
        # completed local evidence without dispatching fresh model calls.
        if (not is_3b(state) and worker_config is not None and ledger.get("current") is not None
                and selected_checkpoint.enabled(state)
                and not ledger.get("terminal")):
            ledger["next_execution"] = (ledger["current"].get("execution", 1) + 1)
            ledger["current"] = None
            ledger.pop("terminal", None)
        scopes, accepted, prefix = verified_prefix(root, run_dir, state)
        rebuild_replacement_selections(state, scopes)
        persist()
        register_committed(root, run_dir, state)
        if ledger.get("terminal") is True:
            if state.get("selection_block_reason") == "run_blocked_budget_exhausted":
                raise RunBudgetExhausted("run_blocked_budget_exhausted")
            current = ledger.get("current") or {}
            if state.get("selection_block_reason") == "selection_blocked_insufficient_admitted_candidates":
                results = [{"label": label, "admitted": row.get("status") == "admitted", "summary": row}
                           for label, row in current.get("admissions", {}).items()]
                if is_3b(state):
                    state.update(phase="selection-blocked", selection_status="blocked",
                        selection_block_reason="selection_blocked_insufficient_admitted_candidates")
                    persist()
                    raise ValueError("selection_blocked_insufficient_admitted_candidates")
                pm._block_selection_for_insufficient_admitted_candidates(run_dir, state, results)
            raise ValueError(str(state.get("selection_block_reason") or "capability_selection_terminal"))
        if state.get("selection_status") == "selected":
            verify_published_chain(root, run_dir, state)
        # Reject all admitted current evidence before allowing any other model call.
        valid_current_candidates(root, run_dir, state)
        for index in range(len(prefix), len(scopes)):
            scope = scopes[index]
            current = ledger.get("current")
            if current is None:
                current = {"order_index": index, "capability_id": scope["capability_id"],
                    "base_sha256": canonical_sha(accepted), "admissions": {}, "selection_attempts": [],
                    "execution": ledger.pop("next_execution", 1)}
                ledger["current"] = current
                state["candidate_attempts"] = {}
                state["candidate_admissions"] = {}
            state.update(selection_status="pending", phase="generating-capability")
            state.pop("selection_block_reason", None)
            persist()
            adopted = try_adopt(root, run_dir, state, scope, index, accepted) if selected_checkpoint.enabled(state) else None
            if adopted is not None:
                proposal, record, selection = adopted
                pointer = selected_checkpoint.prepare_checkpoint(run_dir, state,
                    scope["capability_id"], index, accepted, proposal, selection)
                assert_epoch(root, state)
                _selected_step(root, run_dir, state, scopes, index, accepted, prefix, selection)
                checked_scopes, checked_accepted, checked_prefix = verified_prefix(root, run_dir, state)
                if checked_scopes != scopes or checked_accepted != accepted or checked_prefix != prefix:
                    raise ValueError("checkpoint_accepted_predecessor_changed")
                selected_checkpoint.commit_checkpoint(run_dir, state, pointer, selection, proposal, writer=atomic_json)
                accepted = proposal
                prefix.append(record)
                persist()
                register_committed(root, run_dir, state)
                continue
            for label in candidate_labels(state):
                existing = scope_workspace(run_dir, label, index, generation(state), current.get("execution", 1))
                if (existing / "analysis-input").exists():
                    pm._validate_input_freshness(root, existing, state)
            results = []
            if effective_workers == 1:
                for label in candidate_labels(state):
                    admission = current["admissions"].get(label)
                    if admission is None or admission.get("retryable") is True:
                        if slice_exhausted():
                            state.update(phase="paused-between-slices", selection_status="pending")
                            state.pop("selection_block_reason", None)
                            persist()
                            return {
                                "run_id": state["run_id"],
                                "status": "paused",
                                "phase": "paused-between-slices",
                                "selection_status": "pending",
                                "paused_at": "before_candidate",
                                "candidate": label,
                                "capability_id": scope["capability_id"],
                                "scope_index": index,
                                "total_invocations": ledger["total_invocations"],
                                "new_dispatches": slice_dispatches[0],
                            }
                        budget_root = candidate_root(run_dir, label, generation(state))
                        workspace = scope_workspace(run_dir, label, index, generation(state), current.get("execution", 1))
                        def checkpoint(progress, label=label):
                            state["candidate_attempts"][label] = {"status": progress["status"],
                                "attempt_count": progress["total_invocations"], "capability_append": {
                                    key: deepcopy(progress.get(key)) for key in ("order", "completed", "status", "total_invocations", "errors")}}
                            persist()
                        try:
                            workspace.mkdir(parents=True, exist_ok=True)
                            prepared = workspace / "analysis-input"
                            if not prepared.exists():
                                shutil.copytree(run_dir / "analysis-input", prepared)
                            pm._validate_input_freshness(root, workspace, state)
                            def cost_budget(phase, *, known_evidence_calls=0, label=label):
                                # Shared reservations span scopes and recovery; a local
                                # scope ledger must never grant a fresh lineage budget.
                                remaining_candidates = sum(1 for other in candidate_labels(state)
                                    if other != label and (current["admissions"].get(other) is None
                                        or current["admissions"][other].get("retryable") is True))
                                future_scopes = len(scopes) - index - 1
                                return scope_cost_budget(phase,
                                    remaining_run=state.get("mvg.run_invocation_limit", 192) - ledger["total_invocations"],
                                    remaining_lineage=pm.MVG_CANDIDATE_INVOCATION_LIMIT - ledger["lineage_invocations"][label],
                                    remaining_candidates=remaining_candidates, known_evidence_calls=known_evidence_calls,
                                    future_scopes=future_scopes)
                            def inline():
                                service_state = state
                                if is_3b(state):
                                    service_state = deepcopy(state)
                                    service_state.update(runtime_slot=label, runtime_execution=current.get("execution", 1))
                                from _b_route_3b_segmented_runtime import is_segmented_state, slice_pause_guard
                                if is_segmented_state(service_state):
                                    with slice_pause_guard(slice_exhausted):
                                        return generate_append(root, service_state, workspace,
                                            invoke_factory=lambda target: invoke_factory(budget_root, target, label),
                                            before_call=lambda phase, request_identity=None: reserve(phase, label, request_identity),
                                            checkpoint=checkpoint, scope_index=index, accepted_seed=accepted,
                                            selected_records=prefix, cost_budget=cost_budget,
                                            replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(state) else None)
                                return generate_append(root, service_state, workspace,
                                    invoke_factory=lambda target: invoke_factory(budget_root, target, label),
                                    before_call=lambda phase, request_identity=None: reserve(phase, label, request_identity),
                                    checkpoint=checkpoint, scope_index=index, accepted_seed=accepted,
                                    selected_records=prefix, cost_budget=cost_budget,
                                    replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(state) else None)
                            if worker_config is None:
                                result = inline()
                            else:
                                from _mvg_capability_worker import run_candidate
                                private_state = deepcopy(state)
                                private_state["capability_selection"]["current"] = None
                                if is_3b(state):
                                    private_state["runtime_slot"] = label
                                    private_state["runtime_execution"] = current.get("execution", 1)
                                private_state.pop("candidate_admissions", None)
                                private_state.pop("candidate_attempts", None)
                                deadline_options = {}
                                if is_3b(state):
                                    remaining = remaining_time(state, label)
                                    if remaining is not None:
                                        if int(remaining) < 1:
                                            raise RunBudgetExhausted("b_route_active_time_cannot_fund_worker")
                                        candidate_deadlines[label] = _monotonic() + remaining
                                        deadline_options["timeout_sec"] = remaining
                                lifecycle_name = "lifecycle"
                                recovery = state.get("b_route_review_recovery")
                                if recovery and label == "candidate-1" and index == 0:
                                    lifecycle_name = "lifecycle-review-recovery-" + str(state.get("b_route_review_worker_attempt", 1))
                                if state.get("b_route_synthesis_recovery") and label == "candidate-2" and index == 0:
                                    lifecycle_name = "lifecycle-synthesis-recovery-1"
                                if state.get("b_route_partial_generation_recovery") and label == "candidate-2" and index == 0:
                                    lifecycle_name = "lifecycle-input-budget-recovery-1"
                                if state.get("b_route_input_path_recovery") and label == "candidate-2" and index == 0:
                                    lifecycle_name = "lifecycle-p1"
                                if state.get("b_route_mvg_synthesis_recovery") and label == "candidate-2" and index == 0:
                                    from _b_route_mvg_synthesis_recovery import NAMESPACE
                                    lifecycle_name = "lifecycle-" + NAMESPACE
                                if lifecycle_name == "lifecycle" and (workspace / lifecycle_name).exists():
                                    local_ledger_path = workspace / "capability-append/append-ledger.json"
                                    local_ledger = load_json(local_ledger_path, {}) if local_ledger_path.is_file() else {}
                                    clean_pause = (
                                        state.get("phase") == "paused-between-slices"
                                        or local_ledger.get("status") == "paused"
                                        or (isinstance(admission, dict) and admission.get("status") == "paused")
                                    )
                                    if clean_pause:
                                        slice_idx = 2
                                        while (workspace / f"{lifecycle_name}-s{slice_idx}").exists():
                                            slice_idx += 1
                                        lifecycle_name = f"{lifecycle_name}-s{slice_idx}"
                                result = run_candidate(workspace / lifecycle_name, {
                                    "root": str(root.resolve()), "run_dir": str(run_dir.resolve()),
                                    "workspace": str(workspace.resolve()), "state": private_state,
                                    "scope_index": index, "accepted_seed": accepted,
                                    "selected_records": prefix, "runner": worker_config},
                                    reserve=lambda phase, request_identity=None: reserve(phase, label, request_identity),
                                    cost_budget=cost_budget, outcome=publish_outcome, inline=inline,
                                    replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(state) else None,
                                    should_pause=slice_exhausted if is_3b(state) else None,
                                    **({"child_env": {"NEWROGUE_3B_MAX_WORKERS": str(effective_workers)}}
                                       if max_workers is not None else {}),
                                    **deadline_options)
                                checkpoint(result)
                            if result.get("status") == "paused":
                                admission = {
                                    "candidate": label,
                                    "status": "paused",
                                    "lineage": f"{label}-r{generation(state)}",
                                    "generation": generation(state),
                                    "execution": current.get("execution", 1),
                                    "workspace": workspace.relative_to(run_dir).as_posix(),
                                    "errors": result.get("errors", []),
                                    "append_terminal": False,
                                    "retryable": True,
                                    "total_invocations": result["total_invocations"],
                                }
                                current["admissions"][label] = admission
                                state["candidate_admissions"][label] = deepcopy(admission)
                                state.update(phase="paused-between-slices", selection_status="pending")
                                state.pop("selection_block_reason", None)
                                persist()
                                return {
                                    "run_id": state["run_id"],
                                    "status": "paused",
                                    "phase": "paused-between-slices",
                                    "selection_status": "pending",
                                    "paused_at": "candidate",
                                    "candidate": label,
                                    "capability_id": scope["capability_id"],
                                    "scope_index": index,
                                    "total_invocations": ledger["total_invocations"],
                                    "new_dispatches": slice_dispatches[0],
                                }
                            admission = {"candidate": label, "status": result["status"], "lineage": f"{label}-r{generation(state)}",
                                "generation": generation(state),
                                "execution": current.get("execution", 1),
                                "workspace": workspace.relative_to(run_dir).as_posix(), "errors": result.get("errors", []),
                                "append_terminal": result["status"] != "admitted", "retryable": False,
                                "total_invocations": result["total_invocations"]}
                            if admission["status"] == "admitted":
                                for key, name in (("proposal", "proposal.json"), ("proof", "admission-review.json"),
                                                  ("execution", "admission-execution.json")):
                                    admission[key + "_path"] = (workspace / name).relative_to(run_dir).as_posix()
                                    admission[key + "_sha256"] = file_sha(workspace / name)
                                candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission)
                                validation = pm.validate_proposal(root, state, result["accepted"],
                                    append_requirement_ids=set(scope["cumulative_requirement_ids"]))
                                state["candidate_attempts"][label].update(status="valid", validation=validation,
                                    proposal_sha256=admission["proposal_sha256"])
                        except RunBudgetExhausted:
                            raise
                        except SlicePauseRequested:
                            admission = {
                                "candidate": label,
                                "status": "paused",
                                "lineage": f"{label}-r{generation(state)}",
                                "generation": generation(state),
                                "execution": current.get("execution", 1),
                                "workspace": workspace.relative_to(run_dir).as_posix(),
                                "errors": [],
                                "append_terminal": False,
                                "retryable": True,
                                "total_invocations": sum(row.get("candidate") == label and
                                    row.get("capability_id") == scope["capability_id"] and
                                    row.get("generation", 1) == generation(state) and
                                    row.get("execution", 1) == current.get("execution", 1) for row in ledger.get("calls", [])),
                            }
                            current["admissions"][label] = admission
                            state["candidate_admissions"][label] = deepcopy(admission)
                            state.update(phase="paused-between-slices", selection_status="pending")
                            state.pop("selection_block_reason", None)
                            persist()
                            return {
                                "run_id": state["run_id"],
                                "status": "paused",
                                "phase": "paused-between-slices",
                                "selection_status": "pending",
                                "paused_at": "candidate",
                                "candidate": label,
                                "capability_id": scope["capability_id"],
                                "scope_index": index,
                                "total_invocations": ledger["total_invocations"],
                                "new_dispatches": slice_dispatches[0],
                            }
                        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
                            admission = {"candidate": label, "status": "execution-failed", "lineage": f"{label}-r{generation(state)}",
                                "generation": generation(state),
                                "execution": current.get("execution", 1),
                                "workspace": workspace.relative_to(run_dir).as_posix(),
                                "retryable": not is_3b(state) and isinstance(exc, (OSError, RuntimeError)),
                                "append_terminal": is_3b(state) or not isinstance(exc, (OSError, RuntimeError)),
                                "total_invocations": sum(row.get("candidate") == label and
                                    row.get("capability_id") == scope["capability_id"] and
                                    row.get("generation", 1) == generation(state) and
                                    row.get("execution", 1) == current.get("execution", 1) for row in ledger.get("calls", [])),
                                "errors": [{"code": "candidate_execution_failed", "error_type": pm.classify_review_error(exc),
                                            "detail": str(exc)[:2000]}]}
                            state["candidate_attempts"][label] = deepcopy(admission)
                        current["admissions"][label] = admission
                        state["candidate_admissions"][label] = deepcopy(admission)
                        persist()
                    if admission["status"] == "admitted":
                        candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission)
                    elif is_3b(state):
                        ledger["terminal"] = True
                        state.update(phase="selection-blocked", selection_status="blocked",
                            selection_block_reason="selection_blocked_insufficient_admitted_candidates")
                        persist()
                        raise ValueError("selection_blocked_insufficient_admitted_candidates")
                    results.append({"label": label, "admitted": admission["status"] == "admitted", "summary": admission})
                    cost_failure = next((row for row in admission.get("errors", []) if isinstance(row, dict)
                        and row.get("code") == "append_stage_cost_budget_insufficient"), None)
                    if cost_failure is not None:
                        ledger["terminal"] = True
                        persist()
                        raise ValueError(cost_failure["detail"])
            else:
                ordered_labels = list(candidate_labels(state))
                pending_labels = [
                    lbl for lbl in ordered_labels
                    if current["admissions"].get(lbl) is None
                    or current["admissions"][lbl].get("retryable") is True
                ]
                if pending_labels and slice_exhausted():
                    state.update(phase="paused-between-slices", selection_status="pending")
                    state.pop("selection_block_reason", None)
                    persist()
                    return {
                        "run_id": state["run_id"],
                        "status": "paused",
                        "phase": "paused-between-slices",
                        "selection_status": "pending",
                        "paused_at": "before_candidate",
                        "candidate": pending_labels[0],
                        "capability_id": scope["capability_id"],
                        "scope_index": index,
                        "total_invocations": ledger["total_invocations"],
                        "new_dispatches": slice_dispatches[0],
                    }

                workspaces_by_label = {}
                outcomes_by_label = {}
                runnable_jobs = []
                deferred_labels = []
                if max_new_dispatches is not None:
                    # Cap concurrently launched candidates by the remaining slice dispatch budget.
                    with coord_lock:
                        remaining_slice = max(1, max_new_dispatches - slice_dispatches[0])
                    deferred_labels = pending_labels[remaining_slice:]
                    pending_labels = pending_labels[:remaining_slice]
                for label in pending_labels:
                    prior_adm = current["admissions"].get(label)
                    budget_root = candidate_root(run_dir, label, generation(state))
                    workspace = scope_workspace(run_dir, label, index, generation(state), current.get("execution", 1))
                    workspaces_by_label[label] = workspace

                    def checkpoint_parallel(progress, label=label):
                        with coord_lock:
                            state["candidate_attempts"][label] = {
                                "status": progress["status"],
                                "attempt_count": progress["total_invocations"],
                                "capability_append": {
                                    key: deepcopy(progress.get(key))
                                    for key in ("order", "completed", "status", "total_invocations", "errors")
                                },
                            }
                            persist()

                    def cost_budget_parallel(phase, *, known_evidence_calls=0, label=label):
                        with coord_lock:
                            cur_gen = generation(state)
                            cur_exec = current.get("execution", 1)
                            other_future_run = 0
                            for other in candidate_labels(state):
                                if other == label:
                                    continue
                                other_adm = current["admissions"].get(other)
                                if other_adm is None or other_adm.get("retryable") is True:
                                    charged_other = sum(
                                        1 for row in ledger.get("calls", [])
                                        if row.get("candidate") == other
                                        and row.get("capability_id") == scope["capability_id"]
                                        and row.get("generation", 1) == cur_gen
                                        and row.get("execution", 1) == cur_exec
                                    )
                                    other_future_run += max(0, (2 + known_evidence_calls) - charged_other)
                            future_scopes = len(scopes) - index - 1
                            budget_doc = scope_cost_budget(
                                phase,
                                remaining_run=state.get("mvg.run_invocation_limit", 192) - ledger["total_invocations"],
                                remaining_lineage=pm.MVG_CANDIDATE_INVOCATION_LIMIT - ledger["lineage_invocations"][label],
                                remaining_candidates=0,
                                known_evidence_calls=known_evidence_calls,
                                future_scopes=future_scopes,
                            )
                            budget_doc["future"]["run"] += other_future_run
                            return budget_doc

                    def inline_parallel(
                        label=label,
                        workspace=workspace,
                        budget_root=budget_root,
                        checkpoint_cb=checkpoint_parallel,
                        cost_cb=cost_budget_parallel,
                    ):
                        from _b_route_3b_segmented_runtime import stage5_worker_cap
                        # Nested Stage-5 inside concurrent candidates stays single-worker.
                        with stage5_worker_cap(1):
                            return _inline_parallel_body(label, workspace, budget_root, checkpoint_cb, cost_cb)

                    def _inline_parallel_body(label, workspace, budget_root, checkpoint_cb, cost_cb):
                        with coord_lock:
                            service_state = deepcopy(state)
                            if is_3b(state):
                                service_state.update(runtime_slot=label, runtime_execution=current.get("execution", 1))
                        from _b_route_3b_segmented_runtime import is_segmented_state, slice_pause_guard
                        if is_segmented_state(service_state):
                            with slice_pause_guard(slice_exhausted):
                                return generate_append(
                                    root,
                                    service_state,
                                    workspace,
                                    invoke_factory=lambda target: invoke_factory(budget_root, target, label),
                                    before_call=lambda phase, request_identity=None: reserve(phase, label, request_identity),
                                    checkpoint=checkpoint_cb,
                                    scope_index=index,
                                    accepted_seed=accepted,
                                    selected_records=prefix,
                                    cost_budget=cost_cb,
                                    replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(state) else None,
                                )
                        return generate_append(
                            root,
                            service_state,
                            workspace,
                            invoke_factory=lambda target: invoke_factory(budget_root, target, label),
                            before_call=lambda phase, request_identity=None: reserve(phase, label, request_identity),
                            checkpoint=checkpoint_cb,
                            scope_index=index,
                            accepted_seed=accepted,
                            selected_records=prefix,
                            cost_budget=cost_cb,
                            replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(state) else None,
                        )

                    try:
                        workspace.mkdir(parents=True, exist_ok=True)
                        prepared = workspace / "analysis-input"
                        if not prepared.exists():
                            shutil.copytree(run_dir / "analysis-input", prepared)
                        pm._validate_input_freshness(root, workspace, state)
                        if worker_config is None:
                            runnable_jobs.append((label, inline_parallel))
                        else:
                            from _mvg_capability_worker import run_candidate
                            private_state = deepcopy(state)
                            private_state["capability_selection"]["current"] = None
                            if is_3b(state):
                                private_state["runtime_slot"] = label
                                private_state["runtime_execution"] = current.get("execution", 1)
                            private_state.pop("candidate_admissions", None)
                            private_state.pop("candidate_attempts", None)
                            deadline_options = {}
                            if is_3b(state):
                                remaining = remaining_time(state, label)
                                if remaining is not None:
                                    if int(remaining) < 1:
                                        raise RunBudgetExhausted("b_route_active_time_cannot_fund_worker")
                                    candidate_deadlines[label] = _monotonic() + remaining
                                    deadline_options["timeout_sec"] = remaining
                            lifecycle_name = "lifecycle"
                            recovery = state.get("b_route_review_recovery")
                            if recovery and label == "candidate-1" and index == 0:
                                lifecycle_name = "lifecycle-review-recovery-" + str(state.get("b_route_review_worker_attempt", 1))
                            if state.get("b_route_synthesis_recovery") and label == "candidate-2" and index == 0:
                                lifecycle_name = "lifecycle-synthesis-recovery-1"
                            if state.get("b_route_partial_generation_recovery") and label == "candidate-2" and index == 0:
                                lifecycle_name = "lifecycle-input-budget-recovery-1"
                            if state.get("b_route_input_path_recovery") and label == "candidate-2" and index == 0:
                                lifecycle_name = "lifecycle-p1"
                            if state.get("b_route_mvg_synthesis_recovery") and label == "candidate-2" and index == 0:
                                from _b_route_mvg_synthesis_recovery import NAMESPACE
                                lifecycle_name = "lifecycle-" + NAMESPACE
                            if lifecycle_name == "lifecycle" and (workspace / lifecycle_name).exists():
                                local_ledger_path = workspace / "capability-append/append-ledger.json"
                                local_ledger = load_json(local_ledger_path, {}) if local_ledger_path.is_file() else {}
                                clean_pause = (
                                    state.get("phase") == "paused-between-slices"
                                    or local_ledger.get("status") == "paused"
                                    or (isinstance(prior_adm, dict) and prior_adm.get("status") == "paused")
                                )
                                if clean_pause:
                                    slice_idx = 2
                                    while (workspace / f"{lifecycle_name}-s{slice_idx}").exists():
                                        slice_idx += 1
                                    lifecycle_name = f"{lifecycle_name}-s{slice_idx}"

                            def worker_task(
                                label=label,
                                workspace=workspace,
                                lifecycle_name=lifecycle_name,
                                private_state=private_state,
                                deadline_options=deadline_options,
                                cost_cb=cost_budget_parallel,
                                inline_cb=inline_parallel,
                                checkpoint_cb=checkpoint_parallel,
                            ):
                                res = run_candidate(
                                    workspace / lifecycle_name,
                                    {
                                        "root": str(root.resolve()),
                                        "run_dir": str(run_dir.resolve()),
                                        "workspace": str(workspace.resolve()),
                                        "state": private_state,
                                        "scope_index": index,
                                        "accepted_seed": accepted,
                                        "selected_records": prefix,
                                        "runner": worker_config,
                                    },
                                    reserve=lambda phase, request_identity=None: reserve(phase, label, request_identity),
                                    cost_budget=cost_cb,
                                    outcome=publish_outcome,
                                    inline=inline_cb,
                                    replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(state) else None,
                                    should_pause=slice_exhausted if is_3b(state) else None,
                                    child_env={"NEWROGUE_3B_MAX_WORKERS": "1"},
                                    **deadline_options,
                                )
                                checkpoint_cb(res)
                                return res

                            runnable_jobs.append((label, worker_task))
                    except Exception as exc:
                        outcomes_by_label[label] = ("err", exc)
                        if isinstance(exc, RunBudgetExhausted):
                            break

                if runnable_jobs and not any(
                    tag == "err" and isinstance(val, RunBudgetExhausted)
                    for tag, val in outcomes_by_label.values()
                ):
                    pool_size = min(effective_workers, len(runnable_jobs))
                    pool = concurrent.futures.ThreadPoolExecutor(max_workers=pool_size)
                    futs = {}
                    try:
                        futs = {lbl: pool.submit(fn) for lbl, fn in runnable_jobs}
                        for lbl, fut in futs.items():
                            try:
                                outcomes_by_label[lbl] = ("ok", fut.result())
                            except concurrent.futures.CancelledError:
                                continue
                            except Exception as exc:
                                outcomes_by_label[lbl] = ("err", exc)
                                if isinstance(exc, RunBudgetExhausted):
                                    # Hard run budget exhaustion: never start queued candidates.
                                    for other in futs.values():
                                        other.cancel()
                    except BaseException:
                        for other in futs.values():
                            other.cancel()
                        pool.shutdown(wait=True, cancel_futures=True)
                        raise
                    pool.shutdown(wait=True, cancel_futures=True)
                    for lbl, _fn in runnable_jobs:
                        if lbl not in outcomes_by_label:
                            deferred_labels.append(lbl)

                paused_candidate = None
                for label in ordered_labels:
                    if label not in outcomes_by_label:
                        continue
                    workspace = workspaces_by_label[label]
                    tag, payload = outcomes_by_label[label]
                    if tag == "ok":
                        result = payload
                        if result.get("status") == "paused":
                            admission = {
                                "candidate": label,
                                "status": "paused",
                                "lineage": f"{label}-r{generation(state)}",
                                "generation": generation(state),
                                "execution": current.get("execution", 1),
                                "workspace": workspace.relative_to(run_dir).as_posix(),
                                "errors": result.get("errors", []),
                                "append_terminal": False,
                                "retryable": True,
                                "total_invocations": result["total_invocations"],
                            }
                            if paused_candidate is None:
                                paused_candidate = label
                        else:
                            admission = {
                                "candidate": label,
                                "status": result["status"],
                                "lineage": f"{label}-r{generation(state)}",
                                "generation": generation(state),
                                "execution": current.get("execution", 1),
                                "workspace": workspace.relative_to(run_dir).as_posix(),
                                "errors": result.get("errors", []),
                                "append_terminal": result["status"] != "admitted",
                                "retryable": False,
                                "total_invocations": result["total_invocations"],
                            }
                            if admission["status"] == "admitted":
                                for key, name in (
                                    ("proposal", "proposal.json"),
                                    ("proof", "admission-review.json"),
                                    ("execution", "admission-execution.json"),
                                ):
                                    admission[key + "_path"] = (workspace / name).relative_to(run_dir).as_posix()
                                    admission[key + "_sha256"] = file_sha(workspace / name)
                                candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission)
                                validation = pm.validate_proposal(
                                    root,
                                    state,
                                    result["accepted"],
                                    append_requirement_ids=set(scope["cumulative_requirement_ids"]),
                                )
                                state["candidate_attempts"].setdefault(label, {}).update(
                                    status="valid",
                                    validation=validation,
                                    proposal_sha256=admission["proposal_sha256"],
                                )
                    else:
                        exc = payload
                        if isinstance(exc, RunBudgetExhausted):
                            raise exc
                        if isinstance(exc, SlicePauseRequested):
                            admission = {
                                "candidate": label,
                                "status": "paused",
                                "lineage": f"{label}-r{generation(state)}",
                                "generation": generation(state),
                                "execution": current.get("execution", 1),
                                "workspace": workspace.relative_to(run_dir).as_posix(),
                                "errors": [],
                                "append_terminal": False,
                                "retryable": True,
                                "total_invocations": sum(
                                    row.get("candidate") == label
                                    and row.get("capability_id") == scope["capability_id"]
                                    and row.get("generation", 1) == generation(state)
                                    and row.get("execution", 1) == current.get("execution", 1)
                                    for row in ledger.get("calls", [])
                                ),
                            }
                            if paused_candidate is None:
                                paused_candidate = label
                        elif isinstance(exc, (OSError, RuntimeError, ValueError, KeyError, TypeError)):
                            admission = {
                                "candidate": label,
                                "status": "execution-failed",
                                "lineage": f"{label}-r{generation(state)}",
                                "generation": generation(state),
                                "execution": current.get("execution", 1),
                                "workspace": workspace.relative_to(run_dir).as_posix(),
                                "retryable": not is_3b(state) and isinstance(exc, (OSError, RuntimeError)),
                                "append_terminal": is_3b(state) or not isinstance(exc, (OSError, RuntimeError)),
                                "total_invocations": sum(
                                    row.get("candidate") == label
                                    and row.get("capability_id") == scope["capability_id"]
                                    and row.get("generation", 1) == generation(state)
                                    and row.get("execution", 1) == current.get("execution", 1)
                                    for row in ledger.get("calls", [])
                                ),
                                "errors": [
                                    {
                                        "code": "candidate_execution_failed",
                                        "error_type": pm.classify_review_error(exc),
                                        "detail": str(exc)[:2000],
                                    }
                                ],
                            }
                            state["candidate_attempts"][label] = deepcopy(admission)
                        else:
                            raise exc
                    current["admissions"][label] = admission
                    state["candidate_admissions"][label] = deepcopy(admission)
                    persist()

                processed_labels = [lbl for lbl in ordered_labels if lbl in outcomes_by_label]
                terminal_failure = is_3b(state) and any(
                    current["admissions"][lbl]["status"] not in ("admitted", "paused")
                    for lbl in processed_labels
                )
                if terminal_failure:
                    # Match sequential semantics: a terminal 3B candidate failure is never
                    # masked as a resumable pause by a sibling candidate.
                    ledger["terminal"] = True
                    state.update(
                        phase="selection-blocked",
                        selection_status="blocked",
                        selection_block_reason="selection_blocked_insufficient_admitted_candidates",
                    )
                    persist()
                    raise ValueError("selection_blocked_insufficient_admitted_candidates")
                if paused_candidate is None and deferred_labels:
                    paused_candidate = next(lbl for lbl in ordered_labels if lbl in deferred_labels)

                if paused_candidate is not None:
                    state.update(phase="paused-between-slices", selection_status="pending")
                    state.pop("selection_block_reason", None)
                    persist()
                    return {
                        "run_id": state["run_id"],
                        "status": "paused",
                        "phase": "paused-between-slices",
                        "selection_status": "pending",
                        "paused_at": "candidate",
                        "candidate": paused_candidate,
                        "capability_id": scope["capability_id"],
                        "scope_index": index,
                        "total_invocations": ledger["total_invocations"],
                        "new_dispatches": slice_dispatches[0],
                    }

                for label in ordered_labels:
                    admission = current["admissions"][label]
                    if admission["status"] == "admitted":
                        candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission)
                    elif is_3b(state):
                        ledger["terminal"] = True
                        state.update(
                            phase="selection-blocked",
                            selection_status="blocked",
                            selection_block_reason="selection_blocked_insufficient_admitted_candidates",
                        )
                        persist()
                        raise ValueError("selection_blocked_insufficient_admitted_candidates")
                    results.append({"label": label, "admitted": admission["status"] == "admitted", "summary": admission})
                    cost_failure = next(
                        (
                            row for row in admission.get("errors", [])
                            if isinstance(row, dict) and row.get("code") == "append_stage_cost_budget_insufficient"
                        ),
                        None,
                    )
                    if cost_failure is not None:
                        ledger["terminal"] = True
                        persist()
                        raise ValueError(cost_failure["detail"])
            if sum(row["admitted"] for row in results) != len(candidate_labels(state)):
                ledger["terminal"] = any(row["summary"].get("append_terminal") is True for row in results)
                persist()
                if is_3b(state):
                    state.update(phase="selection-blocked", selection_status="blocked",
                        selection_block_reason="selection_blocked_insufficient_admitted_candidates")
                    persist()
                    raise ValueError("selection_blocked_insufficient_admitted_candidates")
                pm._block_selection_for_insufficient_admitted_candidates(run_dir, state, results)
            aliases = current.get("aliases")
            if aliases is None:
                labels = list(candidate_labels(state))
                random.Random(canonical_sha({"run": state["run_id"], "scope": scope})).shuffle(labels)
                aliases = dict(zip(alias_keys(state), labels))
                current["aliases"] = aliases
            if set(aliases) != set(alias_keys(state)) or set(aliases.values()) != set(candidate_labels(state)):
                raise ValueError("capability_selection_aliases_changed")
            identity = selection_identity(state, scope, index, accepted, current["admissions"], aliases)
            input_sha = canonical_sha(identity)
            if current.get("input_sha256") is not None and (current["input_sha256"] != input_sha
                    or current.get("input_identity") != identity):
                raise ValueError("capability_selection_input_identity_changed")
            current.update(input_identity=identity, input_sha256=input_sha)
            state["admitted_candidates"] = list(candidate_labels(state))
            state["selection_input_candidates"] = list(candidate_labels(state))
            persist()
            selection = None
            selection_root = run_dir / "capability-selection" / f"scope-{index + 1}"
            if generation(state) > 1:
                selection_root = run_dir / "capability-selection" / f"generation-{generation(state)}" / f"scope-{index + 1}"
            if current.get("execution", 1) > 1:
                selection_root /= f"execution-{current['execution']}"
            attempts = current["selection_attempts"]
            for recorded in attempts:
                if recorded.get("status") == "running":
                    # A receipt written before journal publication can be
                    # recovered locally. Missing output keeps the reserved
                    # attempt consumed; it never earns a free retry slot.
                    number = recorded["attempt"]
                    if _selector_recovery_active(state):
                        from _b_route_selector_recovery import selector_workspace
                        workspace = selector_workspace(root, state, index, number)
                    else:
                        workspace = selection_root / f"attempt-{number}"
                    output = workspace / "llm-sandbox" / f"attempt-{number}" / "selection/selection.json"
                    receipt_path = workspace / "selection-receipt.json"
                    if receipt_path.is_file():
                        result = load_json(output, {})
                        label = aliases.get(result.get("selected"))
                        if label not in candidate_labels(state):
                            raise ValueError("capability_selection_recovered_output_invalid")
                        proposal, proof, _ = candidate_artifacts(root, run_dir, state, scopes, index, accepted,
                                                                prefix, current["admissions"][label])
                        recorded.update(status="completed", aliases=deepcopy(aliases), admissions=deepcopy(current["admissions"]),
                            input_identity=identity, input_sha256=input_sha, selected_candidate=label,
                            record=proof["records"][-1], proposal_sha256=canonical_sha(proposal),
                            selection_path=output.relative_to(run_dir).as_posix(), selection_sha256=file_sha(output),
                            receipt_path=receipt_path.relative_to(run_dir).as_posix(), receipt_sha256=file_sha(receipt_path))
                    else:
                        recorded.update(status="interrupted", error="selection_receipt_missing")
                        if is_3b(state):
                            ledger["terminal"] = True
                            persist()
                            raise ValueError("b_route_selection_completed_evidence_not_published")
                if recorded.get("status") != "completed":
                    continue
                _selected_step(root, run_dir, state, scopes, index, accepted, prefix, recorded)
                selection = recorded
                break
            while selection is None and len(attempts) < pm.MVG_SELECTION_ATTEMPT_LIMIT:
                if slice_exhausted():
                    current["stage"] = "selection-paused"
                    state.update(phase="paused-between-slices", selection_status="pending")
                    state.pop("selection_block_reason", None)
                    persist()
                    return {
                        "run_id": state["run_id"],
                        "status": "paused",
                        "phase": "paused-between-slices",
                        "selection_status": "pending",
                        "paused_at": "before_selection",
                        "capability_id": scope["capability_id"],
                        "scope_index": index,
                        "total_invocations": ledger["total_invocations"],
                        "new_dispatches": slice_dispatches[0],
                    }
                paused_attempt = next((row for row in attempts if row.get("status") == "paused"), None)
                current["stage"] = "selection-preparing"
                number = paused_attempt["attempt"] if paused_attempt is not None else (len(attempts) + 1)
                if _selector_recovery_active(state):
                    from _b_route_selector_recovery import selector_workspace
                    workspace = selector_workspace(root, state, index, number)
                else:
                    workspace = selection_root / f"attempt-{number}"
                workspace.mkdir(parents=True, exist_ok=True)
                prepared = workspace / "analysis-input"
                if not prepared.exists():
                    shutil.copytree(run_dir / "analysis-input", prepared)
                for alias, label in aliases.items():
                    proposal, _, _ = candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix,
                                                        current["admissions"][label])
                    atomic_json(workspace / f"{alias}.json", proposal)
                from _mvg_capability_generation import complete_scope_context, review_projection
                from _mvg_evidence_transport import model_context, lossless_context
                from _b_route_planning_runtime import wire_delivery
                complete_wire = is_3b(state) and wire_delivery(state) is not None
                comparison = {alias: (lambda value: value if complete_wire else model_context(value))(
                    complete_scope_context(prepared, scope, accepted, load_json(workspace / f"{alias}.json"))) for alias in aliases}
                if is_3b(state):
                    from _b_route_planning_runtime import wire, compact
                    selection_work = compact._work(None)
                    encoded_comparison = wire.factor_lossless_context(comparison, work=selection_work)
                    wire.artifact_text(encoded_comparison, work=selection_work)
                else:
                    selection_work = None
                    encoded_comparison = lossless_context(comparison)
                atomic_json(workspace / "comparison-context.json", encoded_comparison)
                for alias in aliases:
                    projected, _ = review_projection(scope, accepted, load_json(workspace / f"{alias}.json"))
                    atomic_json(workspace / f"comparison-{alias}.json", projected)
                atomic_json(workspace / "accepted-seed.json", accepted)
                projected_seed, _ = review_projection(scope, accepted, accepted)
                atomic_json(workspace / "comparison-seed.json", projected_seed)
                public_identity = {key: value for key, value in identity.items() if key != "candidates"}
                public_identity["candidates"] = {alias: {key: value for key, value in candidate.items()
                    if key != "lineage"} for alias, candidate in identity["candidates"].items()}
                prompt = (("Compare only the admitted increments in " + ", ".join(alias + ".json" for alias in aliases) + ". ")
                    + "accepted-seed.json is read-only context and is never a candidate or fallback. All candidates share the "
                    "same frozen input and base. Do not demand coverage of future Capabilities. Rank source fidelity, "
                    "journey coherence, affected handoffs, verification feasibility and cumulative impact. Select one "
                    "candidate without mixing. Read comparison-context.json for complete relevant frozen authority "
                    "and evidence. Its lossless references are defined in the same file. All candidates passed machine and independent semantic admission; "
                    "return only viable reviews, no additional hard veto. Candidate order and labels convey no quality. "
                    "Return strict selection JSON with unique consecutive ranks; the winner must rank 1. No tools.\n" +
                    pm.json.dumps({"scope": scope, "identity": public_identity}, ensure_ascii=False))
                if complete_wire:
                    from _b_route_planning_runtime import selector_materials, selector_prompt
                    materials = selector_materials(state, load_json(prepared / "b-route-prepared.json"), scope,
                        public_identity, accepted, {label: load_json(workspace / f"{alias}.json")
                            for alias, label in aliases.items()}, aliases, workspace, work=selection_work)
                    prompt = selector_prompt(materials, work=selection_work)
                if paused_attempt is not None:
                    recorded = paused_attempt
                else:
                    recorded = {"attempt": number, "status": "preparing"}
                    if is_3b(state):
                        recorded.update(generation=generation(state), execution=current.get("execution", 1))
                persist()
                try:
                    pm._validate_input_freshness(root, run_dir, state)
                    from _mvg_capability_generation import preflight_runner_payload
                    from _b_route_planning_runtime import enabled, selection_schema
                    schema = selection_schema(state) if enabled(state) else pm.mvg_selection_output_schema(incumbent_present=False)
                    # Measure the exact runner wrapper with all complete files.
                    sandbox = workspace / "llm-sandbox" / f"attempt-{number}" / "selection"
                    sandbox.mkdir(parents=True, exist_ok=True)
                    if not complete_wire:
                        for alias in aliases:
                            shutil.copyfile(workspace / f"comparison-{alias}.json", sandbox / f"{alias}.json")
                        shutil.copyfile(workspace / "comparison-seed.json", sandbox / "accepted-seed.json")
                        shutil.copyfile(workspace / "comparison-context.json", sandbox / "comparison-context.json")
                    preflight_runner_payload(workspace, number, prompt, schema, "selection.json")
                    future_scopes = len(scopes) - index - 1
                    selector_cost_preflight(workspace / "stage-cost.json",
                        remaining_run=state.get("mvg.run_invocation_limit", 192) - ledger["total_invocations"],
                        lineage_invocations=ledger["lineage_invocations"], future_scopes=future_scopes, state=state)
                    def dispatch_selection(request_identity=None):
                        def publish(reservation):
                            recorded.update(status="running", reservation_id=reservation["reservation_id"])
                            if all(row is not recorded for row in attempts):
                                attempts.append(recorded)
                            current["stage"] = "selection-executing"
                        return reserve("selection", request_identity=request_identity, publish=publish)
                    selected_invoke = (selector_factory(workspace, outcome=publish_outcome) if is_3b(state)
                        else selector_factory(workspace))
                    if is_3b(state):
                        from _b_route_3b_segmented_runtime import is_segmented_state, slice_pause_guard
                        if is_segmented_state(state):
                            with slice_pause_guard(slice_exhausted):
                                output, execution = selected_invoke(prompt, number,
                                    output_name="selection.json", output_schema_path=workspace / "output-schema.json",
                                    output_schema=schema, before_dispatch=dispatch_selection)
                        else:
                            output, execution = selected_invoke(prompt, number,
                                output_name="selection.json", output_schema_path=workspace / "output-schema.json",
                                output_schema=schema, before_dispatch=dispatch_selection)
                    else:
                        output, execution = selected_invoke(prompt, number,
                            output_name="selection.json", output_schema_path=workspace / "output-schema.json",
                            output_schema=schema, before_dispatch=dispatch_selection)
                    result = parse_model_json(output)
                    errors = selection_errors(state, result, candidate_labels=set(candidate_labels(state)),
                        incumbent_present=False, alias_mapping=aliases, viable_labels=set(candidate_labels(state)))
                    if errors:
                        raise ValueError("capability_selection_output_invalid:" + str(errors))
                    receipt = {"schema_version": "newrouge.mvg-selection-execution-receipt.v1",
                        "attempt": number, "backend": backend, "analysis_identity_sha256": state["analysis_identity_sha256"],
                        "selection_input_sha256": input_sha, "output_sha256": file_sha(output),
                        "runner_info": execution["backend_info"], "runner_receipt": execution["receipt"], "returncode": 0}
                    if is_3b(state):
                        receipt["execution_binding"] = execution["execution_binding"]
                    receipt_path = workspace / "selection-receipt.json"
                    atomic_json(receipt_path, receipt)
                    label = aliases[result["selected"]]
                    proposal, proof, _ = candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix,
                                                           current["admissions"][label])
                    recorded.update(status="completed", aliases=deepcopy(aliases), admissions=deepcopy(current["admissions"]),
                        input_identity=identity, input_sha256=input_sha, selected_candidate=label,
                        record=proof["records"][-1], proposal_sha256=canonical_sha(proposal),
                        selection_path=output.relative_to(run_dir).as_posix(), selection_sha256=file_sha(output),
                        receipt_path=receipt_path.relative_to(run_dir).as_posix(), receipt_sha256=file_sha(receipt_path))
                    _selected_step(root, run_dir, state, scopes, index, accepted, prefix, recorded)
                    selection = deepcopy(recorded)
                except RunBudgetExhausted:
                    raise
                except SlicePauseRequested:
                    if any(row is recorded for row in attempts):
                        recorded["status"] = "paused"
                    current["stage"] = "selection-paused"
                    state.update(phase="paused-between-slices", selection_status="pending")
                    state.pop("selection_block_reason", None)
                    persist()
                    return {
                        "run_id": state["run_id"],
                        "status": "paused",
                        "phase": "paused-between-slices",
                        "selection_status": "pending",
                        "paused_at": "selection",
                        "attempt": number,
                        "capability_id": scope["capability_id"],
                        "scope_index": index,
                        "total_invocations": ledger["total_invocations"],
                        "new_dispatches": slice_dispatches[0],
                    }
                except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
                    if all(row is not recorded for row in attempts):
                        raise
                    recorded.update(status="failed", error=str(exc))
                    if is_3b(state):
                        ledger["terminal"] = True
                        persist()
                        raise
                persist()
            if selection is None:
                if ledger["total_invocations"] >= state.get("mvg.run_invocation_limit", 192):
                    raise RunBudgetExhausted("run_blocked_budget_exhausted")
                ledger["terminal"] = True
                raise ValueError("capability_selection_bounded_attempts_exhausted:" + str(
                    attempts[-1].get("error", "selection_failed") if attempts else "no_attempt"))
            proposal, record = _selected_step(root, run_dir, state, scopes, index, accepted, prefix, selection)
            if selected_checkpoint.enabled(state):
                current["stage"] = "checkpoint-preparing"
                current["checkpoint_preparation"] = {"status": "pending"}
                persist()
                pointer = selected_checkpoint.prepare_checkpoint(run_dir, state,
                    scope["capability_id"], index, accepted, proposal, selection)
                current["checkpoint_preparation"].update(status="prepared", pointer=pointer)
                persist()
                # Recheck frozen input and all receipts after staging, before visibility.
                _selected_step(root, run_dir, state, scopes, index, accepted, prefix, selection)
                checked_scopes, checked_accepted, checked_prefix = verified_prefix(root, run_dir, state)
                if checked_scopes != scopes or checked_accepted != accepted or checked_prefix != prefix:
                    raise ValueError("checkpoint_accepted_predecessor_changed")
                selected_checkpoint.commit_checkpoint(run_dir, state, pointer, selection, proposal, writer=atomic_json)
            else:
                ledger["selected"].append(selection)
                ledger.update(accepted_sha256=canonical_sha(proposal), current=None)
            accepted = proposal
            prefix.append(record)
            rebuild_replacement_selections(state, scopes)
            persist()
            register_committed(root, run_dir, state)
        proof = admission_proof(state, seed, scopes, prefix, accepted)
        errors = pm.candidate_admission_errors(root, state, accepted, proof)
        if errors:
            raise ValueError("capability_selection_final_admission_invalid:" + str(errors))
        selected_costs = {}
        for step in ledger["selected"]:
            if step.get("kind") == "adoption":
                continue
            label = step["selected_candidate"]
            selected_costs[label] = selected_costs.get(label, 0) + step["admissions"][label]["total_invocations"]
        execution = {"schema_version": "newrouge.mvg-capability-admission-execution.v1",
            "analysis_identity_sha256": state["analysis_identity_sha256"], "proposal_sha256": canonical_sha(accepted),
            "semantic_review_sha256": canonical_sha(proof), "records_sha256": canonical_sha(prefix),
            "total_invocations": sum(selected_costs.values()), "lineage_invocations": selected_costs}
        if is_3b(state):
            from _b_route_planning_runtime import aggregate_execution
            execution = aggregate_execution(state, accepted, proof, sum(selected_costs.values()), selected_costs)
        workspace = run_dir / "accepted-chain"
        if generation(state) > 1:
            workspace /= f"generation-{generation(state)}"
        atomic_json(workspace / "admission-review.json", proof)
        atomic_json(workspace / "admission-execution.json", execution)
        atomic_json(workspace / "proposal.json", accepted)
        atomic_json(run_dir / "proposal.json", accepted)
        state.update(phase="generated", selection_status="selected", selected_candidate="winner-chain",
            selected_admission_review={"path": (workspace / "admission-review.json").relative_to(root).as_posix(),
                "execution_path": (workspace / "admission-execution.json").relative_to(root).as_posix(),
                "proposal_sha256": canonical_sha(accepted), "proof_sha256": file_sha(workspace / "admission-review.json"),
                "execution_sha256": file_sha(workspace / "admission-execution.json")})
        state.pop("selection_block_reason", None)
        persist()
        from _mvg_global_audit import audit
        if not is_3b(state):
            audit(root, run_dir, state)
        return {"run_id": state["run_id"], "proposal_sha256": file_sha(run_dir / "proposal.json"),
                "selected": "winner-chain", "candidate_count": len(candidate_labels(state)), "capability_count": len(scopes)}
    except selected_checkpoint.CheckpointCommitOutcomeUnknown:
        # Only sidecar evidence is safe when the authoritative replace outcome is unknown.
        raise
    except RunBudgetExhausted:
        ledger["terminal"] = True
        state.update(phase="run_blocked_budget_exhausted", selection_status="blocked",
            selection_block_reason="run_blocked_budget_exhausted")
        persist()
        raise
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        current = ledger.get("current") or {}
        if current.get("stage") == "checkpoint-preparing":
            current.setdefault("checkpoint_preparation", {}).update(status="failed", reason=str(exc)[:2000])
            if isinstance(exc, ValueError):
                ledger["terminal"] = True
        if current.get("stage") == "selection-preparing":
            current["preparation_error"] = {"code": "selection_preparation_failed",
                "error_type": pm.classify_review_error(exc), "detail": str(exc)[:2000]}
            ledger["terminal"] = True
        if state.get("selection_block_reason") != "selection_blocked_insufficient_admitted_candidates":
            state.update(phase="selection-blocked", selection_status="blocked", selection_block_reason=str(exc))
        persist()
        raise


def rebuild_replacement_selections(state, scopes):
    """Recover this derived projection from committed checkpoints, never from attempts."""
    for reopened in state.get("reopen_history", []):
        reopened["replacement_selections"] = [{"capability_id": scopes[position]["capability_id"],
            "selected_candidate": step["selected_candidate"], "checkpoint": deepcopy(step["checkpoint"])}
            for position, step in enumerate(state["capability_selection"]["selected"])
            if (step.get("generation", 1) if step.get("kind") == "adoption" else
                step["admissions"][step["selected_candidate"]].get("generation", 1)) == reopened["generation"]]
