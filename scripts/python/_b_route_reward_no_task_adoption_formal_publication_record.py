"""Formal publication record."""

from __future__ import annotations

from _b_route_reward_no_task_adoption_formal_legacy_baseline import _verify_cumulative_manifest_preservation
from _b_route_reward_no_task_adoption_formal_legacy_baseline import _verify_unchanged_gameplay_baseline
from _b_route_reward_no_task_adoption_formal_legacy_tasks import _verify_downstream_origin_and_binding_stage
from _b_route_reward_no_task_adoption_formal_legacy_tasks import _verify_retained_legacy_task_status
from _b_route_reward_no_task_adoption_formal_publication_observations import _verify_policy_and_task_time_boundaries
from _b_route_reward_no_task_adoption_formal_publication_observations import _verify_read_only_publication_observation
from pathlib import Path
from typing import Any


def _read_published_reward_records(_owner, diagnostics, plan_id, operation_id, root):
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"

    catalog_doc, catalog_dg, catalog_raw = _owner._safe_read_json(root, _owner.CATALOG_PATH, diagnostics)
    policy_doc, policy_dg, policy_raw = _owner._safe_read_json(root, _owner.POLICY_PATH, diagnostics)
    origins_doc, origins_dg, origins_raw = _owner._safe_read_json(root, _owner.ORIGINS_PATH, diagnostics)
    plan_doc, plan_dg, plan_raw = _owner._safe_read_json(root, plan_rel, diagnostics)
    commit_doc, commit_dg, commit_raw = _owner._safe_read_json(root, commit_rel, diagnostics)

    schema_checks: dict[str, bool] = {}
    for rel, raw in (
        (_owner.CATALOG_PATH, catalog_raw),
        (_owner.POLICY_PATH, policy_raw),
        (_owner.ORIGINS_PATH, origins_raw),
        (plan_rel, plan_raw),
        (commit_rel, commit_raw),
    ):
        if raw is None:
            schema_checks[rel] = False
            continue
        checked = _owner.records.validate_record(raw, path=rel)
        schema_checks[rel] = bool(checked.ok)
        if not checked.ok and checked.diagnostic is not None:
            diagnostics.append(checked.diagnostic.to_dict())
    return plan_rel, commit_rel, catalog_doc, catalog_dg, policy_doc, policy_dg, origins_doc, origins_dg, plan_doc, plan_dg, commit_doc, commit_dg, schema_checks


def _select_committed_reward_head(_owner, diagnostics, plan_id, operation_id, catalog_doc, strict_pre_3c):
    active_head_ops: list[str] = []
    plan_head_ops: list[str] = []
    if isinstance(catalog_doc, dict):
        for sh in catalog_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            r_ref = sh.get("receipt_ref")
            ent = r_ref.get("entity_id") if isinstance(r_ref, dict) else None
            if type(ent) is str:
                active_head_ops.append(ent)
                if any(
                    isinstance(pr, dict) and pr.get("entity_id") == plan_id
                    for pr in (sh.get("plan_refs") or [])
                ):
                    plan_head_ops.append(ent)

    read_target_op_id = operation_id
    if strict_pre_3c:
        if operation_id not in set(active_head_ops):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.CATALOG_PATH,
                f"active scope_head == {operation_id} under strict_pre_3c=True",
                sorted(set(active_head_ops)),
                _owner.CATALOG_PATH,
            ))
    elif operation_id not in set(active_head_ops) and plan_head_ops:
        read_target_op_id = sorted(set(plan_head_ops))[0]
    return read_target_op_id


def _summarize_shared_reward_publication(
    _owner, start_len, diagnostics, plan_rel, plan_id, commit_rel, operation_id, catalog_doc, catalog_dg,
    policy_dg, origins_dg, plan_doc, plan_dg, commit_doc, commit_dg, schema_checks, read_target_op_id,
    strict_pre_3c, read_rc, read_out, live_read_bytes_unchanged, policy_default_route, a_write_allowed,
    policy_revision, pre_task_temporal_proof, gameplay_baseline_verified, mvg_checks, master_tasks,
    back_rows, gameplay_rows, post_legacy_tasks, legacy_preserved, catalog_rev, binding_ref_count,
    downstream_mode,
):
    summary = {
        "ok": len(diagnostics) == start_len,
        "operation_id": operation_id,
        "read_target_operation_id": read_target_op_id,
        "plan_id": plan_id,
        "strict_pre_3c": bool(strict_pre_3c),
        "downstream_mode": downstream_mode,
        "record_digests": {
            _owner.CATALOG_PATH: catalog_dg,
            _owner.POLICY_PATH: policy_dg,
            _owner.ORIGINS_PATH: origins_dg,
            plan_rel: plan_dg,
            commit_rel: commit_dg,
        },
        "schema_checks": schema_checks,
        "catalog_revision": catalog_rev,
        "policy_revision": policy_revision,
        "scope_head_count": len(catalog_doc.get("scope_heads") or []) if isinstance(catalog_doc, dict) else 0,
        "binding_ref_count": binding_ref_count,
        "policy_default_route": policy_default_route,
        "a_write_allowed": a_write_allowed,
        "pre_task_temporal_proof": pre_task_temporal_proof,
        "gameplay_baseline_verified": gameplay_baseline_verified,
        "mvg_baselines_preserved": mvg_checks,
        "legacy_taskmaster_preserved": legacy_preserved,
        "master_task_count": len(master_tasks),
        "back_task_count": len(back_rows),
        "gameplay_task_count": len(gameplay_rows),
        "post_legacy_task_count": len(post_legacy_tasks),
        "read_context_status": (read_out or {}).get("status"),
        "read_context_formal_adoption": (read_out or {}).get("formal_adoption"),
        "read_context_input_set_digest": (read_out or {}).get("input_set_digest"),
        "read_context_resume_ref": ((read_out or {}).get("context") or {}).get("resume_ref"),
        "live_read_rc": read_rc,
        "live_read_bytes_unchanged": live_read_bytes_unchanged,
    }
    return summary, plan_doc, commit_doc, read_out


def _verify_ac3_shared_publication_and_identity(_owner, root: Path, operation_id: str, plan_id: str, strict_pre_3c: bool, diagnostics: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    start_len = len(diagnostics)
    plan_rel, commit_rel, catalog_doc, catalog_dg, policy_doc, policy_dg, origins_doc, origins_dg, plan_doc, plan_dg, commit_doc, commit_dg, schema_checks = _read_published_reward_records(
        _owner, diagnostics, plan_id, operation_id, root,
    )

    # Resolve active scope head operation_id for plan_id (supports Story 5.3+ head advancement)
    read_target_op_id = _select_committed_reward_head(
        _owner, diagnostics, plan_id, operation_id, catalog_doc, strict_pre_3c,
    )

    # Validate via public b-route-adoption --stage read --context (AT MOST ONCE per verify call!)
    read_rc, read_out, live_read_bytes_unchanged = _verify_read_only_publication_observation(
        _owner, diagnostics, plan_id, commit_rel, operation_id, root, read_target_op_id,
    )

    # Policy boundary checks (rev 1 requires default_route='A' & a_write_allowed=True; rev > 1 allows Story 5.8 switch)
    policy_default_route, a_write_allowed, policy_revision, pre_task_temporal_proof = _verify_policy_and_task_time_boundaries(
        _owner, diagnostics, commit_rel, policy_doc, plan_doc, commit_doc, strict_pre_3c,
    )

    # Under strict_pre_3c=True, verify Game.Core/** + Game.Godot/** normalized digests match reward-scope-baseline.v1.json
    gameplay_baseline_verified = _verify_unchanged_gameplay_baseline(
        _owner, diagnostics, root, strict_pre_3c,
    )

    # MVG cumulative baselines preserved + zero second synonymous Reward Flow
    mvg_checks = _verify_cumulative_manifest_preservation(_owner, diagnostics, root)

    # Taskmaster triplet legacy preservation & Story 5.3+ forward-compatible check
    master_tasks, back_rows, gameplay_rows, post_legacy_tasks, legacy_preserved = _verify_retained_legacy_task_status(
        _owner, diagnostics, root,
    )

    catalog_rev, binding_ref_count, downstream_mode = _verify_downstream_origin_and_binding_stage(
        _owner, diagnostics, plan_id, catalog_doc, origins_doc, strict_pre_3c, back_rows, gameplay_rows,
        post_legacy_tasks,
    )

    return _summarize_shared_reward_publication(
        _owner, start_len, diagnostics, plan_rel, plan_id, commit_rel, operation_id, catalog_doc,
        catalog_dg, policy_dg, origins_dg, plan_doc, plan_dg, commit_doc, commit_dg, schema_checks,
        read_target_op_id, strict_pre_3c, read_rc, read_out, live_read_bytes_unchanged,
        policy_default_route, a_write_allowed, policy_revision, pre_task_temporal_proof,
        gameplay_baseline_verified, mvg_checks, master_tasks, back_rows, gameplay_rows,
        post_legacy_tasks, legacy_preserved, catalog_rev, binding_ref_count, downstream_mode,
    )
