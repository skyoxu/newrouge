"""Switch record."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_default_switch_record(_owner, root: Path | str, *, operation_id: str, rehearsal_binding_digest: str, rehearsal_log_path: str | None, rehearsal_log_raw_digest: str | None) -> dict[str, Any]:
    """Construct compact versioned summary docs/planning/b-route/default-switch-record.v1.json."""
    root_path = _owner.observability._validate_root(root)
    pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    orig_raw, orig_doc = _owner._read_json(root_path, _owner.ORIGINS_PATH)
    cat_raw, cat_doc = _owner._read_json(root_path, _owner.CATALOG_PATH)
    sw_commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    commit_raw, _ = _owner._read_json(root_path, sw_commit_rel)
    ev_raw = _owner._read_bytes(root_path, _owner.REWARD_DUAL_PATH_EVIDENCE_PATH)
    assert pol_raw is not None and orig_raw is not None and cat_raw is not None and commit_raw is not None and ev_raw is not None

    sb = pol_doc["switch_boundary"]
    preserved_b = sorted(row["task_id"] for row in orig_doc.get("tasks", []))
    return {
        "schema_version": _owner.SWITCH_RECORD_SCHEMA,
        "story_key": "5-8-在证据齐备后切换新增需求默认入口为b",
        "operation_id": operation_id,
        "target_scope": _owner.TARGET_SCOPE,
        "contract_version": _owner.CONTRACT_VERSION,
        "policy": {
            "path": _owner.POLICY_PATH,
            "policy_id": pol_doc["policy_id"],
            "policy_revision": pol_doc["policy_revision"],
            "default_route": sb["default_route"],
            "a_write_allowed": sb["a_write_allowed"],
            "allowed_a_operations": list(sb["allowed_a_operations"]),
            "raw_digest": _owner.codec.raw_digest(pol_raw),
            "canonical_digest": _owner.codec.canonical_digest(pol_doc),
        },
        "commit_receipt": {
            "path": sw_commit_rel,
            "operation_id": operation_id,
            "raw_digest": _owner.codec.raw_digest(commit_raw),
        },
        "catalog": {
            "path": _owner.CATALOG_PATH,
            "revision": cat_doc["revision"],
            "raw_digest": _owner.codec.raw_digest(cat_raw),
        },
        "origins": {
            "path": _owner.ORIGINS_PATH,
            "revision": orig_doc["revision"],
            "raw_digest": _owner.codec.raw_digest(orig_raw),
            "preserved_b_task_ids": preserved_b,
        },
        "prerequisites": {
            "story_4_9_consumer_alignment_verified": True,
            "story_4_10_windows_fault_recovery_verified": True,
            "story_5_7_reward_dual_path_evidence_path": _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            "story_5_7_reward_dual_path_evidence_digest": _owner.codec.raw_digest(ev_raw),
        },
        "rehearsal": {
            "rehearsal_binding_digest": rehearsal_binding_digest,
            "rehearsal_log_path": rehearsal_log_path,
            "rehearsal_log_raw_digest": rehearsal_log_raw_digest,
            "isolated_compensation_verified": True,
            "live_pointers_mutated_during_rehearsal": False,
        },
        "invariants": {
            "default_b_enabled": sb["default_route"] == "B",
            "a_write_compatibility_retired": False,
            "runtime_verified": False,
            "whole_game_accepted": False,
            "publish_pointer_mutated": False,
            "second_state_machine_created": False,
            "independent_a_exit_gate_remaining": True,
        },
    }


def _write_switch_record_under_boundary(_owner, root_path: Path, *, operation_id: str, record_doc: dict[str, Any]) -> None:
    """Persist default-switch-record.v1.json under governed business_guard + writer_boundary."""
    _owner.op_scope.initialize_lock_namespace(root_path)
    rec_path = _owner.journal._operation_path(root_path, _owner.SWITCH_RECORD_PATH)
    rec_path.parent.mkdir(parents=True, exist_ok=True)
    before_pol = _owner._read_bytes(root_path, _owner.POLICY_PATH)
    before_cat = _owner._read_bytes(root_path, _owner.CATALOG_PATH)

    def unchanged() -> None:
        _owner._require(
            _owner._read_bytes(root_path, _owner.POLICY_PATH) == before_pol
            and _owner._read_bytes(root_path, _owner.CATALOG_PATH) == before_cat,
            "unchanged policy and catalog while persisting switch record",
            operation_id,
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
        )

    with _owner.op_scope.business_guard(root_path, _owner._policy_scope_ids(), operation_id=operation_id):
        with _owner.op_scope.writer_boundary(root_path, recheck=unchanged):
            _owner.commit._replace(root_path, _owner.SWITCH_RECORD_PATH, _owner.projection.serialized(record_doc))


def _extract_rehearsal_ref_from_commit(_owner, commit_doc: dict[str, Any]) -> tuple[str | None, str | None]:
    for entry in commit_doc.get("authority") or []:
        if not isinstance(entry, dict):
            continue
        epath = entry.get("path")
        if (
            type(epath) is str
            and epath.startswith("logs/")
            and epath.endswith(".json")
            and "b-route-protection" not in epath
        ):
            return epath, entry.get("after_digest") or entry.get("before_digest")
    return None, None
