"""Prior compensation evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _seed_prior_audit_and_budget_evidence(_owner, iso: Path) -> dict[str, str]:
    """Seed and pin real reader-consumed receipts, 3B admission/budget, source epoch, and Ch6 reopen records."""
    adm_path = iso / _owner.ADMISSION_REVIEW_REL
    if not adm_path.is_file():
        adm_path.parent.mkdir(parents=True, exist_ok=True)
        adm_path.write_bytes(_owner.projection.serialized({
            "schema_version": "newrouge.b-route-admission-chain.v1",
            "run_id": "reward-52-mvg-r9",
            "formal_adoption": False,
            "scopes": [{"capability_id": "combat-reward-return", "unit_kind": "governed_planning_closure"}],
        }))

    run_path = iso / _owner.MVG_RUN_REL
    run_path.parent.mkdir(parents=True, exist_ok=True)
    run_doc = _owner.codec.strict_json_loads(run_path.read_bytes()) if run_path.is_file() else {
        "schema_version": "newrouge.b-route-planning-run.v1",
        "run_id": "reward-52-mvg-r9",
        "input_stage": "3b",
        "phase": "generated",
        "selection_status": "selected",
        "planning_runtime": {"limits": {"request_limit": 192, "candidate_budget_sec": 2700}},
    }
    run_doc.setdefault("candidate_budget", {"candidate_budget_sec": 2700, "used_sec": 120, "remaining_sec": 2580})
    run_doc.setdefault("request_budget", {"limit": 192, "used": 12, "reserved": 0})
    run_path.write_bytes(_owner.projection.serialized(run_doc))

    src_ep_path = iso / _owner.SOURCE_EPOCH_REL
    if not src_ep_path.is_file():
        src_ep_path.parent.mkdir(parents=True, exist_ok=True)
        src_ep_path.write_bytes(_owner.projection.serialized({
            "schema_version": "newrouge.b-route-sources-prepared.v1",
            "run_id": "reward-52-src-r5",
            "scope_id": "combat-reward-return",
            "attempt_id": "prepare-01",
            "source_revision": "source-set:42831406a9d1d060ef00e1e1",
            "source_manifest_sha256": "sha256:42831406a9d1d060ef00e1e17264da8e3fd9bc8c564cdc7ca89b71865b4732e8",
        }))

    reopen_path = iso / _owner.REOPEN_RECORD_REL
    reopen_path.parent.mkdir(parents=True, exist_ok=True)
    reopen_path.write_bytes(_owner.projection.serialized({
        "schema_version": "newrouge.b-route-reopen-record.v1",
        "task_id": 134,
        "task_ids": [134],
        "plan_id": _owner.dual_path.DEFAULT_PLAN_ID,
        "scope_id": "combat-reward-return",
        "status": "reopened",
        "reopened": True,
        "epoch": 4,
        "reopen_count": 2,
        "stop_loss_count": 1,
    }))

    rels = (_owner.SWITCH_COMMIT_PATH, _owner.ADOPT_COMMIT_REL, _owner.ADMISSION_REVIEW_REL, _owner.MVG_RUN_REL, _owner.SOURCE_EPOCH_REL, _owner.REOPEN_RECORD_REL)
    digests = {rel: _owner.codec.raw_digest((iso / rel).read_bytes()) for rel in rels}
    assert _owner._verify_prior_audit_and_budget_evidence(iso, digests)
    return digests


def _verify_prior_audit_and_budget_evidence(_owner, iso: Path, baseline_digests: dict[str, str]) -> bool:
    """Verify byte-for-byte preservation AND real B-route reader consumption across all 6 artifacts."""
    for rel, exp_dg in baseline_digests.items():
        fp = iso / rel
        if not fp.is_file() or _owner.codec.raw_digest(fp.read_bytes()) != exp_dg:
            return False
    for rcpt_rel in (_owner.SWITCH_COMMIT_PATH, _owner.ADOPT_COMMIT_REL):
        if not _owner.records.validate_record((iso / rcpt_rel).read_bytes(), path=rcpt_rel).ok:
            return False
    adm_doc = _owner.codec.strict_json_loads((iso / _owner.ADMISSION_REVIEW_REL).read_bytes())
    run_doc = _owner.codec.strict_json_loads((iso / _owner.MVG_RUN_REL).read_bytes())
    src_doc = _owner.codec.strict_json_loads((iso / _owner.SOURCE_EPOCH_REL).read_bytes())
    budget_view = _owner.planning_page._budget(run_doc)
    reopen_chk = _owner.ch6_recovery._check_epoch_and_reopen_revocations(iso, 134)
    return (
        isinstance(adm_doc, dict) and adm_doc.get("schema_version") == "newrouge.b-route-admission-chain.v1"
        and isinstance(run_doc, dict) and isinstance(run_doc.get("candidate_budget"), dict)
        and budget_view.get("request_limit") == 192 and budget_view.get("budget_exhausted") is False
        and isinstance(src_doc, dict) and src_doc.get("schema_version") == "newrouge.b-route-sources-prepared.v1"
        and bool(src_doc.get("source_revision"))
        and reopen_chk.get("ok") is False and reopen_chk.get("resume_ref") == _owner.REOPEN_RECORD_REL
    )


def _build_comp_request(_owner, iso: Path, operation_id: str) -> dict[str, Any]:
    _, pol_before = _owner._read_json(iso, _owner.POLICY_PATH)
    assert isinstance(pol_before, dict)
    cand = _owner.default_switch.build_candidate_policy(
        iso,
        current_policy_doc=pol_before,
        target_default_route="A",
        a_write_allowed=True,
    )
    return _owner.default_switch.build_switch_request(
        iso,
        operation_id=operation_id,
        action="compensate_policy_switch",
        candidate_policy=cand,
        rehearsal_receipt_ref=None,
        rehearsal_receipt_digest=None,
        compensates=_owner._switch_compensates_relation(iso, _owner.default_switch.DEFAULT_OPERATION_ID),
    )
