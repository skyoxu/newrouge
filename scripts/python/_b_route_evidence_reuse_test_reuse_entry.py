"""Evidence reuse test reuse entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_evidence_reuse_reuse_command_binding as _reuse_command_binding
import _b_route_evidence_reuse_reuse_identity_check as _reuse_identity_check
import _b_route_evidence_reuse_reuse_raw_proof as _reuse_raw_proof
import _b_route_evidence_reuse_reuse_receipt_sources as _reuse_receipt_sources
import _b_route_evidence_reuse_reuse_result as _reuse_result
import _b_route_evidence_reuse_reuse_snapshot_binding as _reuse_snapshot_binding


def evaluate_test_evidence_reuse(
    _owner, root: Path, execution_root: Path, *, test_spec: dict[str, Any],
    current_identity: dict[str, Any], candidate_run_dirs: list[str | Path],
    referencing_flow_ids: list[str], requirement_routes: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Evaluate prior MVG runs for exact same-snapshot, same-identity test evidence reuse.

    Never splices across different integration snapshots, never allows protocol fixtures to
    satisfy genuine runs, never substitutes planning adoption for runtime evidence, never
    refreshes original_executed_at, and re-parses raw .trx/results.xml from disk.
    """
    test_id = str(current_identity.get("test_id") or test_spec.get("id") or "")
    kind = str(current_identity.get("kind") or test_spec.get("kind") or "")
    expected_selector = (
        str(current_identity.get("selector") or "")
        if kind == "dotnet"
        else Path(str(current_identity.get("path") or "")).stem
    )
    min_tests = int(current_identity.get("min_tests") or 1)
    rejections: list[dict[str, Any]] = []

    def _reject(cand_label: str, code: str, msg: str) -> None:
        rejections.append({
            "entity_id": test_id,
            "candidate": cand_label,
            "reason_code": code,
            "reason": msg,
        })

    # Refuse to reuse if current input_authenticity already failed!
    cur_sem = current_identity.get("verification_semantics") or {}
    if cur_sem.get("input_authenticity_valid") is False:
        _reject("current", "input_authenticity_failed", "Current test failed input authenticity; reuse forbidden")
        return _reuse_result._empty_test_reuse_result(_owner, rejections)

    for raw_cand in candidate_run_dirs or []:
        cand_label = str(raw_cand)
        prior_run_dir = _reuse_receipt_sources._resolve_test_reuse_candidate(_owner, root, raw_cand, cand_label, _reject)
        if prior_run_dir is None:
            continue
        sealed = _reuse_receipt_sources._read_sealed_test_reuse_inputs(_owner, prior_run_dir, cand_label, _reject)
        if sealed is None:
            continue
        input_manifest, prior_receipt = sealed
        matches_snapshot, prior_summary = _reuse_snapshot_binding._check_test_reuse_snapshot(_owner,
            prior_run_dir, cand_label, input_manifest, prior_receipt, current_identity, _reject,
        )
        if not matches_snapshot:
            continue
        command = _reuse_command_binding._read_prior_test_command(_owner, root, prior_run_dir, prior_receipt, cand_label, test_id, _reject)
        if command is None:
            continue
        matched_entry, cdoc = command
        if not _reuse_identity_check._matches_prior_test_identity(_owner,
            matched_entry, cdoc, prior_receipt, cand_label, test_id, kind, current_identity,
            cur_sem, expected_selector, min_tests, _reject,
        ):
            continue
        raw_proof = _reuse_raw_proof._revalidate_prior_test_reports(_owner,
            root, prior_run_dir, matched_entry, prior_receipt, prior_summary, cand_label,
            kind, cur_sem, expected_selector, min_tests, _reject,
        )
        if raw_proof is None:
            continue
        raw_ev, original_ts = raw_proof
        return _reuse_result._format_reused_test_evidence(_owner,
            prior_run_dir, matched_entry, prior_receipt, raw_ev, original_ts, test_id, kind,
            current_identity, cur_sem, referencing_flow_ids, requirement_routes, rejections,
        )

    return _reuse_result._empty_test_reuse_result(_owner, rejections)
