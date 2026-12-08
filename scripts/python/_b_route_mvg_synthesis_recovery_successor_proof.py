"""Mvg synthesis recovery successor proof."""

from __future__ import annotations

from pathlib import Path


def _later_native_proposal(_owner, root, state, record, prior, issue, context):
    """Subsequent original business repair requires an actual valid-schema result."""
    run = _owner.sources.checked_path(root, _owner.RUN_REF)
    owner = _owner.read(root, _owner.RUN_REF + "/run.json")
    _owner.require(_owner.same(owner.get(_owner.REFERENCE), state.get(_owner.REFERENCE)), "later_owner_changed")
    local = _owner.read(run, _owner.WORKSPACE + "/capability-append/append-ledger.json")
    current = local.get("current")
    if context > 1 and prior is None and issue is None:
        _owner.require(type(current) is dict and current.get("context") == context
                and current.get("proposal") is current.get("delta") is current.get("issue") is None
                and current.get("issue_attempts") == {}, "not_native_replacement_context")
        ledger = owner["capability_selection"]
        events = ledger.get("replacement_events", [])
        for event in events:
            if (event.get("candidate") != "candidate-2" or event.get("context") != context
                    or event.get("scope_id") != current["capability_id"]
                    or type(event.get("round")) is not int or not 1 <= event["round"] <= 3
                    or type(event.get("event_number")) is not int or not 1 <= event["event_number"] <= len(events)
                    or not _owner.same(events[event["event_number"] - 1], event)
                    or ledger.get("replacement_depths", {}).get("candidate-2") != event["round"]):
                continue
            if (sum(_owner.same(row, event) for row in local.get("replacement_reservations", [])) == 1
                    and any(row.get("capability_id") == current["capability_id"]
                            and row.get("context") == context - 1 and row.get("issue_id") == event.get("issue_id")
                            and row.get("repair_attempts") == 3 for row in local.get("restarts", []))):
                return
        _owner.require(False, "original_native_replacement_reservation_missing")
    _owner.require(type(current) is dict and _owner.same(current.get("proposal"), prior) and _owner.same(current.get("issue"), issue)
            and current.get("context") == context and type(prior) is dict and type(issue) is dict,
            "not_native_business_repair")
    import _b_route_planning_runtime as runtime
    frozen = runtime.frozen_input(root, state)
    runtime.candidate.check_identity(prior, frozen)  # A repeated schema failure never becomes a business repair.
    rows = [row for row in owner["capability_selection"]["calls"][7:]
            if row.get("candidate") == "candidate-2" and row["request_identity"].get("synthesis") is True
            and row.get("outcome", {}).get("status") == "completed"]
    _owner.require(bool(rows), "new_completed_synthesis_missing")
    for row in reversed(rows):
        binding = runtime.verify_reserved_call(run, row)
        materials = runtime.bound_materials(binding, owner, frozen)
        draft = runtime.decode_generation_output(frozen, materials, runtime.verify_call(binding))
        drafts = [item["value"] for item in materials["root_request"]["input"]["prior_drafts"]] + [draft]
        if _owner.same(_owner._candidate(runtime, frozen, drafts), prior):
            _owner.require(materials["lineage_context"] == context and _owner.same(materials["accepted_seed"], local["accepted"]),
                    "later_proposal_lineage_changed")
            return
    _owner.require(False, "later_proposal_not_actual_completed_synthesis")


def path_preflight(_owner, root):
    """Conservative Windows legacy path bound; does not access the filesystem."""
    run = Path(root).resolve() / _owner.RUN_REF
    base = run / _owner.WORKSPACE
    # Windows DWORD PID: at most 10 decimal digits. Allow a full unsigned
    # 64-bit thread identifier (20 digits), more than the observed runtime.
    suffix = "." + "9" * 10 + "." + "9" * 20 + "." + "f" * 32 + ".tmp"
    leaves = [base / "capability-append/m1/c64/llm-sandbox/attempt-64/r/runner-input-integrity.json",
              base / "capability-append/m1/c64/llm-sandbox/attempt-64/r/output-schema.json",
              base / "capability-append/m1/c64/execution-binding-64-r.json",
              base / "lifecycle-m1/job.json", base / "lifecycle-m1/mailbox/response-999999.json",
              base / "capability-append/stage-costs/m1/64-generate.json",
              run / "recovery/m1/synthesis-claim.json", run / "recovery/m1/committed.json"]
    report = {str(path): len(str(path) + suffix) for path in leaves}
    # Runner protocol/stderr names are longer than r.json but shorter than the
    # integrity basename plus the same conservative 69-character writer suffix.
    _owner.require(max(report.values()) <= 259, "legacy_atomic_path_over_259")
    return {"maximum_atomic_path_chars": max(report.values()), "limit": 259, "paths": report}
