"""Switch rehearsal."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _prepare_live_rehearsal_evidence(_owner, root, candidate_policy):
    root_path = _owner.observability._validate_root(root)
    live_before = _owner._governance_snapshot(root_path)
    _, live_policy_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    cand = _owner.deepcopy(candidate_policy) if candidate_policy is not None else _owner.build_candidate_policy(
        root_path,
        current_policy_doc=live_policy_doc,
        target_default_route="B",
        a_write_allowed=True,
    )
    binding_digest = _owner.compute_rehearsal_binding_digest(
        cand,
        target_scope=_owner.TARGET_SCOPE,
        contract_version=_owner.CONTRACT_VERSION,
    )
    return root_path, live_before, cand, binding_digest


def _run_isolated_switch_and_idempotency(_owner, root_path, cand, td, operation_id):
    iso_root = _owner.Path(td) / "workspace"
    iso_root.mkdir()
    _owner._materialize_isolated_governance_workspace(root_path, iso_root)

    with _owner._active_rehearsal_workspace(iso_root):
        # (a) Candidate switch apply in isolated workspace
        sw_req = _owner.build_switch_request(
            iso_root,
            operation_id=operation_id,
            action="switch_default_to_b",
            candidate_policy=cand,
            rehearsal_receipt_ref=None,
            rehearsal_receipt_digest=None,
        )
        sw_lifecycle = _owner._execute_commit_lifecycle(iso_root, operation_id, sw_req)
    _, switched_pol = _owner._read_json(iso_root, _owner.POLICY_PATH)
    _, switched_cat = _owner._read_json(iso_root, _owner.CATALOG_PATH)
    rehearsal_switch_rev = switched_pol["policy_revision"]
    switch_ok = (
        sw_lifecycle["publish"]["published"] is True
        and switched_pol["switch_boundary"]["default_route"] == "B"
        and switched_pol["switch_boundary"]["a_write_allowed"] is True
        and any(
            sh.get("scope_id") == _owner.TARGET_SCOPE
            and sh["receipt_ref"]["entity_id"] == operation_id
            for sh in switched_cat["scope_heads"]
        )
    )

    # Idempotent repeat of exact same operation_id + request returns noop=True
    repeat_pub = _owner.commit.execute(iso_root, operation_id=operation_id, stage="publish")
    idempotent_noop_ok = repeat_pub.get("published") is True and repeat_pub.get("noop") is True
    return switch_ok, idempotent_noop_ok, rehearsal_switch_rev, iso_root, switched_pol


def _seed_rehearsal_retained_progress(_owner, iso_root):
    tasks_path = iso_root / _owner.task_resolver.TRIPLET["master"]
    master_doc = _owner.codec.strict_json_loads(tasks_path.read_bytes())
    simulated_task_id = 84
    for row in master_doc["master"]["tasks"]:
        if row.get("id") == simulated_task_id:
            row["status"] = "in-progress"
            break
    tasks_after_progress_bytes = _owner.projection.serialized(master_doc)
    tasks_path.write_bytes(tasks_after_progress_bytes)
    tasks_after_progress_digest = _owner.codec.raw_digest(tasks_after_progress_bytes)

    human_note_path = iso_root / "docs/workflows/rehearsal-post-edit-note.md"
    human_note_bytes = b"# Rehearsal Post-Edit Marker\nPreserved across policy compensation.\n"
    human_note_path.parent.mkdir(parents=True, exist_ok=True)
    human_note_path.write_bytes(human_note_bytes)
    human_note_digest = _owner.codec.raw_digest(human_note_bytes)
    return tasks_path, simulated_task_id, tasks_after_progress_digest, human_note_path, human_note_digest


def _rehearse_compensation_and_preservation(
    _owner, cand, rehearsal_switch_rev, iso_root, operation_id, switched_pol, tasks_path,
    simulated_task_id, tasks_after_progress_digest, human_note_path, human_note_digest,
):
    sw_envelope = _owner.journal.read_operation(iso_root, operation_id=operation_id)
    comp_op_id = f"{operation_id}-comp-rehearsal"
    comp_candidate = _owner.build_candidate_policy(
        iso_root,
        current_policy_doc=switched_pol,
        target_default_route="A",
        a_write_allowed=True,
    )
    comp_req = _owner.build_switch_request(
        iso_root,
        operation_id=comp_op_id,
        action="compensate_policy_switch",
        candidate_policy=comp_candidate,
        rehearsal_receipt_ref=None,
        rehearsal_receipt_digest=None,
        compensates=_owner._relation_for(sw_envelope),
    )
    comp_lifecycle = _owner._execute_commit_lifecycle(iso_root, comp_op_id, comp_req)
    _, comp_pol = _owner._read_json(iso_root, _owner.POLICY_PATH)
    _, comp_orig = _owner._read_json(iso_root, _owner.ORIGINS_PATH)
    rehearsal_comp_rev = comp_pol["policy_revision"]

    compensation_ok = (
        comp_lifecycle["publish"]["published"] is True
        and comp_pol["policy_revision"] == rehearsal_switch_rev + 1
        and comp_pol["switch_boundary"]["default_route"] == "A"
        and comp_pol["switch_boundary"]["a_write_allowed"] is True
        and comp_pol["frozen_a_refs"] == cand["frozen_a_refs"]
    )
    post_edit_preserved = (
        human_note_path.is_file()
        and _owner.codec.raw_digest(human_note_path.read_bytes()) == human_note_digest
    )
    task_status_preserved = (
        _owner.codec.raw_digest(tasks_path.read_bytes()) == tasks_after_progress_digest
        and next(
            r.get("status")
            for r in _owner.codec.strict_json_loads(tasks_path.read_bytes())["master"]["tasks"]
            if r.get("id") == simulated_task_id
        )
        == "in-progress"
    )
    comp_b_ids = sorted(row["task_id"] for row in comp_orig.get("tasks", []))
    res_134 = _owner.task_resolver.resolve_task_origin(iso_root, 134)
    res_135 = _owner.task_resolver.resolve_task_origin(iso_root, 135)
    b_origins_preserved = (
        all(tid in comp_b_ids for tid in _owner.EXPECTED_B_TASK_IDS)
        and res_134.get("ok") is True
        and res_134.get("route") == "B"
        and res_135.get("ok") is True
        and res_135.get("route") == "B"
    )
    return compensation_ok, post_edit_preserved, task_status_preserved, b_origins_preserved, rehearsal_comp_rev


def _verify_rehearsal_changes_invalidate_binding(_owner, cand, binding_digest):
    drifted_cand = _owner.deepcopy(cand)
    drifted_cand["switch_boundary"]["allowed_a_operations"] = ["resume-task"]
    drifted_policy_digest = _owner.compute_rehearsal_binding_digest(
        drifted_cand,
        target_scope=_owner.TARGET_SCOPE,
        contract_version=_owner.CONTRACT_VERSION,
    )
    drifted_contract_digest = _owner.compute_rehearsal_binding_digest(
        cand,
        target_scope=_owner.TARGET_SCOPE,
        contract_version="newrouge.b-route-policy.v2",
    )
    drift_invalidates_binding = (
        drifted_policy_digest != binding_digest
        and drifted_contract_digest != binding_digest
    )
    return drift_invalidates_binding


def _close_switch_rehearsal_report(
    _owner, root_path, live_before, cand, binding_digest, diagnostics, switch_ok, idempotent_noop_ok,
    compensation_ok, post_edit_preserved, task_status_preserved, b_origins_preserved,
    drift_invalidates_binding, rehearsal_switch_rev, rehearsal_comp_rev, operation_id,
    rehearsal_log_path, overwrite_log,
):
    live_after = _owner._governance_snapshot(root_path)
    live_untouched = live_before == live_after
    if not live_untouched:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "isolated_rehearsal",
            "live governance and Knowledge publish pointers byte-identical after rehearsal",
            {"before": live_before, "after": live_after},
            _owner.CATALOG_PATH,
        ))

    ok = (
        switch_ok
        and idempotent_noop_ok
        and compensation_ok
        and post_edit_preserved
        and task_status_preserved
        and b_origins_preserved
        and drift_invalidates_binding
        and live_untouched
    )
    receipt = {
        "schema_version": _owner.REHEARSAL_RECEIPT_SCHEMA,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "is_formal_commit": False,
        "live_catalog_mutated": not live_untouched,
        "publish_pointer_mutated": False,
        "operation_id": operation_id,
        "target_scope": _owner.TARGET_SCOPE,
        "contract_version": _owner.CONTRACT_VERSION,
        "candidate_policy_digest": _owner.codec.canonical_digest(cand),
        "rehearsal_binding_digest": binding_digest,
        "rehearsal_switch_policy_revision": rehearsal_switch_rev,
        "rehearsal_compensation_policy_revision": rehearsal_comp_rev,
        "switch_apply_ok": switch_ok,
        "idempotent_noop_ok": idempotent_noop_ok,
        "compensation_apply_ok": compensation_ok,
        "compensation_preserved_post_edits": post_edit_preserved,
        "compensation_preserved_task_status": task_status_preserved,
        "compensation_preserved_b_origins": b_origins_preserved,
        "drift_invalidates_binding": drift_invalidates_binding,
        "preserved_b_task_ids": list(_owner.EXPECTED_B_TASK_IDS),
        "rehearsal_log_path": None,
        "diagnostics": diagnostics,
    }
    if rehearsal_log_path is not None:
        written = _owner._write_non_reserved_log_json(root_path, rehearsal_log_path, receipt, overwrite=overwrite_log)
        receipt["rehearsal_log_path"] = rehearsal_log_path
        receipt["rehearsal_log_raw_digest"] = _owner.codec.raw_digest(written.read_bytes())
    return receipt


def run_isolated_rehearsal(_owner, root: Path | str, *, operation_id: str, candidate_policy: dict[str, Any] | None, rehearsal_log_path: str | None, overwrite_log: bool) -> dict[str, Any]:
    """AC-3: Isolated switch + post-edit/status + governed compensation rehearsal.

    Never mutates live `catalog.v1.json`, `policy.v1.json`, or Knowledge pointers.
    """
    root_path, live_before, cand, binding_digest = _prepare_live_rehearsal_evidence(
        _owner, root, candidate_policy,
    )

    diagnostics: list[dict[str, _owner.Any]] = []
    switch_ok = False
    idempotent_noop_ok = False
    compensation_ok = False
    post_edit_preserved = False
    task_status_preserved = False
    b_origins_preserved = False
    drift_invalidates_binding = False
    rehearsal_switch_rev: int | None = None
    rehearsal_comp_rev: int | None = None

    with _owner.tempfile.TemporaryDirectory(prefix="nr-b-switch-rehearsal-") as td:
        switch_ok, idempotent_noop_ok, rehearsal_switch_rev, iso_root, switched_pol = _run_isolated_switch_and_idempotency(
            _owner, root_path, cand, td, operation_id,
        )

        # (b) Simulate post-switch legitimate Task status progress + human post-edit
        tasks_path, simulated_task_id, tasks_after_progress_digest, human_note_path, human_note_digest = _seed_rehearsal_retained_progress(
            _owner, iso_root,
        )

        # (c) Governed compensation rehearsal restoring default_route="A" monotonically (rev + 1)
        compensation_ok, post_edit_preserved, task_status_preserved, b_origins_preserved, rehearsal_comp_rev = _rehearse_compensation_and_preservation(
            _owner, cand, rehearsal_switch_rev, iso_root, operation_id, switched_pol, tasks_path,
            simulated_task_id, tasks_after_progress_digest, human_note_path, human_note_digest,
        )

        # (d) Drift check: mutating candidate_policy or contract_version invalidates binding digest
        drift_invalidates_binding = _verify_rehearsal_changes_invalidate_binding(
            _owner, cand, binding_digest,
        )

    return _close_switch_rehearsal_report(
        _owner, root_path, live_before, cand, binding_digest, diagnostics, switch_ok, idempotent_noop_ok,
        compensation_ok, post_edit_preserved, task_status_preserved, b_origins_preserved,
        drift_invalidates_binding, rehearsal_switch_rev, rehearsal_comp_rev, operation_id,
        rehearsal_log_path, overwrite_log,
    )
