"""Mvg synthesis recovery synthesis record proof."""

from __future__ import annotations

from pathlib import Path


def _durable(_owner, path, value, *, exclusive):
    _owner.codec.validate_json_value(value)
    import json
    raw = (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    target = path if exclusive else path.with_name(path.name + "." + _owner.uuid.uuid4().hex + ".tmp")
    with target.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        _owner.os.fsync(stream.fileno())
    if not exclusive:
        _owner.os.replace(target, path)
    return raw


def _record(_owner, root, state):
    reference = state.get(_owner.REFERENCE)
    _owner.require(type(reference) is dict and set(reference) == {"schema_version", "record_ref", "record_digest", "artifact_root"}
            and reference["schema_version"] == _owner.SCHEMA and Path(reference["artifact_root"]).resolve() == root
            and reference["record_ref"] == _owner.RUN_REF + "/recovery/" + _owner.NAMESPACE + "/record.json", "typed_reference")
    path = _owner.sources.checked_path(root, reference["record_ref"])
    raw = _owner.codec.read_reference_bytes(root, reference["record_ref"])
    _owner.require(_owner.codec.raw_digest(raw) == reference["record_digest"], "record_changed")
    record = _owner.codec.strict_json_loads(raw)
    fields = {"schema_version", "run_id", "run_ref", "previous_run", "previous_append", "immutable", "transition",
              "history", "root_terminal_observation", "prior_commit", "batch_draft_ref", "batch_draft_digest",
              "batch_binding_digest", "rejected_synthesis_draft_ref", "rejected_synthesis_draft_digest",
              "rejected_synthesis_binding_digest", "schema_rejection", "retained_global_calls", "retained_local_calls",
              "next_global_call", "next_local_call", "maximum_new_synthesis_attempts", "released", "mutable_preimages"}
    _owner.require(set(record) == fields and _owner._integer(record["next_global_call"], 8) and _owner._integer(record["next_local_call"], 3),
            "record_fields_or_next_call_changed")
    _owner.require(record["schema_version"] == _owner.SCHEMA and record["run_id"] == "m4"
            and record["run_ref"] == _owner.RUN_REF and _owner._integer(record["retained_global_calls"], 7)
            and _owner._integer(record["retained_local_calls"], 2) and _owner._integer(record["maximum_new_synthesis_attempts"], 1)
            and _owner._integer(record["released"], 0) and record["prior_commit"] == _owner.PRIOR_COMMIT, "record_identity")
    _owner.require(record["previous_run"]["raw_digest"] == _owner.ORIGINAL_RUN_DIGEST
            and record["previous_append"]["raw_digest"] == _owner.ORIGINAL_APPEND_DIGEST, "literal_original_preimage_changed")
    snapshot = _owner._root_snapshot(root)
    expected_files = {name[len(_owner.RUN_REF) + 1:]: "sha256:" + value["sha256"]
                      for name, value in snapshot["files"].items() if name.startswith(_owner.RUN_REF + "/")
                      and name[len(_owner.RUN_REF) + 1:] not in _owner._MUTABLE}
    _owner.require(record["immutable"]["files"] == expected_files, "original_snapshot_denominator_changed")
    _owner.require(set(record["immutable"]) == {"files", "directories", "sealed_subtrees"}
            and record["immutable"]["sealed_subtrees"] == list(_owner._SEALED), "sealed_old_namespaces_changed")
    projected = {name for name in ("model-execution.json", "candidates/candidate-2/lineage-execution.json")
                 if _owner.RUN_REF + "/" + name in snapshot["files"]}
    _owner.require(set(record["mutable_preimages"]) == projected, "old_projection_archive_missing")
    for name, archived in record["mutable_preimages"].items():
        _owner.require(_owner.codec.raw_digest(_owner.image_bytes(archived)) == "sha256:" + snapshot["files"][_owner.RUN_REF + "/" + name]["sha256"],
                "old_projection_archive_changed:" + name)
    _owner.require(_owner.same(_owner.read(path.parent, "claim.json"), {"schema_version": _owner.SCHEMA, "record_digest": reference["record_digest"],
            "retained_global_calls": 7, "retained_local_calls": 2}), "claim_changed")
    _owner.require(_owner.same(_owner.read(path.parent, "committed.json"), {"record_digest": reference["record_digest"],
            "transition_digest": record["transition"]["transition_digest"]}), "partial_preparation")
    return path, record


def _retained_admission(_owner, ledger, original):
    matches = []
    if ledger.get("current") is not None and ledger["current"].get("order_index") == 0:
        matches.append(ledger["current"])
    for step in ledger.get("selected", []):
        if step.get("input_identity", {}).get("order_index") == 0:
            matches.append(step)
    _owner.require(len(matches) == 1 and _owner.same(matches[0]["admissions"]["candidate-1"], original), "c1_admission_changed")


def validate_recovery(_owner, root, state):
    """Read-only metadata closure; never recursively calls frozen_input/runtime."""
    root = Path(root).resolve()
    _, record = _owner._record(root, state)
    old, previous_append = (_owner.codec.strict_json_loads(_owner.image_bytes(record[key])) for key in ("previous_run", "previous_append"))
    _owner.retained_shape(old, previous_append)
    _owner.require(state["run_id"] == "m4" and _owner.same(state["b_route_execution_transition"], record["transition"])
            and _owner.same(state["b_route_execution_history"], record["history"]), "source_frame_changed")
    for field in ("runtime_identity", "planning_runtime", "mvg.run_invocation_limit", "b_route_campaign_funding",
                  "b_route_input_compact_policy", "b_route_output_schema_policy"):
        _owner.require(_owner.same(state.get(field), old.get(field)), "identity_or_budget_changed:" + field)
    ledger = state["capability_selection"]
    calls = ledger["calls"]
    _owner.require(_owner.same(calls[:7], old["capability_selection"]["calls"])
            and _owner._integer(ledger["total_invocations"], len(calls)) and 7 <= len(calls) <= 192
            and _owner.same([row["number"] for row in calls], list(range(1, len(calls) + 1)))
            and _owner._number(state["active_elapsed_seconds"]) and state["active_elapsed_seconds"] >= old["active_elapsed_seconds"],
            "paid_prefix_or_clock_changed")
    if len(calls) > 7:
        _owner._check_synthesis_claim(root, state, record)
        row = calls[7]
        _owner.require(row["candidate"] == "candidate-2" and row["phase"] == "generate"
                and row["generation"] == row["execution"] == 1 and row["request_identity"]["attempt"] == 3
                and row["request_identity"]["synthesis"] is True, "first_recovery_dispatch_changed")
    _owner.require(_owner.same(ledger["lineage_invocations"], {slot: sum(row.get("candidate") == slot for row in calls)
            for slot in ("candidate-1", "candidate-2", "candidate-3")})
            and all(count <= 64 for count in ledger["lineage_invocations"].values()), "lineage_charge_changed")
    run = _owner.sources.checked_path(root, _owner.RUN_REF)
    _owner._close_immutable(run, record)
    _owner._root_controls(root, record["root_terminal_observation"])
    original = old["capability_selection"]["current"]["admissions"]["candidate-1"]
    if state.get("runtime_slot") is not None and ledger.get("current") is None:
        owner = _owner.read(root, _owner.RUN_REF + "/run.json")
        _owner.require(_owner.same(owner.get(_owner.REFERENCE), state.get(_owner.REFERENCE))
                and _owner.same(owner["capability_selection"]["calls"][:len(calls)], calls)
                and owner["active_elapsed_seconds"] >= state["active_elapsed_seconds"], "worker_owner_changed")
        _owner._retained_admission(owner["capability_selection"], original)
    else:
        _owner._retained_admission(ledger, original)
    local = _owner.read(run, _owner.WORKSPACE + "/capability-append/append-ledger.json")
    _owner.require(_owner.same(local["calls"][:2], previous_append["calls"])
            and local["total_invocations"] == len(local["calls"]) >= 2
            and local["binding"] == previous_append["binding"], "local_charge_or_seed_changed")
    return record
