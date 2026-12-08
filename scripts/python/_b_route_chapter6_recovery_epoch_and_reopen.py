"""Chapter6 recovery epoch and reopen."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter6_recovery_reopen_durable_records as _reopen_durable_records


def _check_registry_revoked_items(
    _owner, revoked_txs, active_plan_ids, active_scope_ids, active_tx_ids, entity_id, reg_val,
    reg_rel, live_epoch,
):
    revoked_hits = sorted(revoked_txs & (active_tx_ids | active_plan_ids))
    if revoked_hits:
        diag = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"revoked_transactions": [], "return_stage": "3B"},
            actual={"revoked_hits": revoked_hits, "return_stage": "3B"},
            resume_ref=reg_rel or "logs/ci/mvg-recovery/registry.json",
        )
        return {
            "ok": False,
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "reason": f"recovery_source_revoked:{revoked_hits[0]}",
            "return_stage": "3B",
            "resume_ref": diag["resume_ref"],
            "live_epoch": live_epoch,
            "diagnostics": [diag],
        }

    # Check registry entries for revoked/reopened matches even when run_dir=None.
    for entry in list((reg_val or {}).get("entries") or []):
        if not isinstance(entry, dict) or not _owner._is_doc_revoked_or_reopened(entry):
            continue
        e_ids = {
            str(entry.get(k))
            for k in ("plan_id", "scope_id", "transaction_id", "task_id")
            if entry.get(k) is not None and str(entry.get(k)).strip()
        }
        if not e_ids or entity_id in e_ids or bool(e_ids & (active_plan_ids | active_scope_ids | active_tx_ids)):
            diag = _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected={"registry_entry_revoked": False, "return_stage": "3B"},
                actual={"entry_ids": sorted(e_ids), "status": entry.get("status"), "return_stage": "3B"},
                resume_ref=reg_rel or "logs/ci/mvg-recovery/registry.json",
            )
            return {
                "ok": False,
                "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                "reason": "recovery_registry_entry_revoked",
                "return_stage": "3B",
                "resume_ref": diag["resume_ref"],
                "live_epoch": live_epoch,
                "diagnostics": [diag],
            }


def _format_invalid_recovery_registry(_owner, reg_val, reg_rel, entity_id):
    diag = _owner._diag(
        _owner.codec.ReasonCode.CONFLICT,
        stage=_owner.codec.Stage.SCHEMA,
        entity_id=entity_id,
        expected="valid mvg-recovery registry.json",
        actual={"error": (reg_val or {}).get("error"), "return_stage": "3B"},
        resume_ref=reg_rel or "logs/ci/mvg-recovery/registry.json",
    )
    return {
        "ok": False,
        "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
        "reason": "recovery_registry_invalid",
        "return_stage": "3B",
        "resume_ref": diag["resume_ref"],
        "live_epoch": None,
        "diagnostics": [diag],
    }


def _check_frozen_recovery_epoch(_owner, run_baseline, live_epoch, durable_signals, entity_id, reg_rel):
    baseline_epoch: int | None = None
    if isinstance(run_baseline, dict) and run_baseline.get("recovery_epoch") is not None:
        try:
            baseline_epoch = int(run_baseline["recovery_epoch"])
        except (TypeError, ValueError):
            baseline_epoch = -1
    elif run_baseline is None and live_epoch > 0 and isinstance(durable_signals, dict):
        prior_ep = durable_signals.get("latest_frozen_recovery_epoch")
        if prior_ep is not None:
            try:
                baseline_epoch = int(prior_ep)
            except (TypeError, ValueError):
                baseline_epoch = -1

    if baseline_epoch is not None and baseline_epoch != live_epoch:
        diag = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"recovery_epoch": baseline_epoch, "return_stage": "3B"},
            actual={"recovery_epoch": live_epoch, "return_stage": "3B"},
            resume_ref=reg_rel or "logs/ci/mvg-recovery/registry.json",
        )
        return {
            "ok": False,
            "reason_code": _owner.codec.ReasonCode.INPUT_STALE.value,
            "reason": f"recovery_epoch_invalidated:{baseline_epoch}->{live_epoch}",
            "return_stage": "3B",
            "resume_ref": diag["resume_ref"],
            "live_epoch": live_epoch,
            "diagnostics": [diag],
        }


def _collect_active_recovery_bindings(
    _owner, root_path, gate_res, run_baseline, entity_id, live_epoch, active_plan_ids,
    active_scope_ids, active_tx_ids, proof_refs_to_check,
):
    if isinstance(gate_res, dict):
        for ref_key in ("plan_refs", "binding_refs"):
            for ref in gate_res.get(ref_key) or []:
                if not isinstance(ref, dict):
                    continue
                for k in ("entity_id", "plan_id"):
                    if ref.get(k):
                        active_plan_ids.add(str(ref[k]))
                ppath = ref.get("path")
                if isinstance(ppath, str) and ppath:
                    pdoc = _owner._safe_read_json(root_path / ppath)
                    if isinstance(pdoc, dict):
                        if pdoc.get("plan_id"):
                            active_plan_ids.add(str(pdoc["plan_id"]))
                        if _owner._is_doc_revoked_or_reopened(pdoc):
                            diag = _owner._diag(
                                _owner.codec.ReasonCode.CONFLICT,
                                stage=_owner.codec.Stage.BUNDLE,
                                entity_id=entity_id,
                                expected={"plan_revoked_or_reopened": False, "return_stage": "3B"},
                                actual={"plan_path": ppath, "status": pdoc.get("status"), "return_stage": "3B"},
                                resume_ref=ppath,
                            )
                            return {
                                "ok": False,
                                "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                                "reason": f"plan_revoked_or_reopened:{ppath}",
                                "return_stage": "3B",
                                "resume_ref": ppath,
                                "live_epoch": live_epoch,
                                "diagnostics": [diag],
                            }
                        for txk in ("transaction_id", "source_transaction_id"):
                            if pdoc.get(txk):
                                active_tx_ids.add(str(pdoc[txk]))
                        proof_refs_to_check.extend(_owner._extract_proof_paths(pdoc))
        for sid in gate_res.get("scope_ids") or []:
            if isinstance(sid, str) and sid:
                active_scope_ids.add(sid)
    if isinstance(run_baseline, dict):
        for pid in run_baseline.get("plan_ids") or []:
            if pid:
                active_plan_ids.add(str(pid))
        for sid in run_baseline.get("scope_ids") or []:
            if sid:
                active_scope_ids.add(str(sid))
        for tx in run_baseline.get("transaction_ids") or []:
            if tx:
                active_tx_ids.add(str(tx))


def _verify_active_recovery_proof_refs(_owner, root_path, proof_refs_to_check, entity_id, live_epoch):
    seen_proofs: set[str] = set()
    for pref in proof_refs_to_check:
        if pref in seen_proofs:
            continue
        seen_proofs.add(pref)
        proof_blocked = _owner._check_proof_ref_revocation(
            root_path,
            pref,
            entity_id=entity_id,
            live_epoch=live_epoch,
        )
        if proof_blocked is not None:
            return proof_blocked


def _check_epoch_and_reopen_revocations(
    _owner, root_path: Path, tid: int, *, gate_res: dict[str, Any] | None,
    run_baseline: dict[str, Any] | None, durable_signals: dict[str, Any] | None,
) -> dict[str, Any]:
    """Honor Story 2.9 epoch clears and reopen revocations independently of marker deletion or run_dir."""
    entity_id = str(tid)
    reg_ok, reg_val, reg_rel = _owner._read_mvg_recovery_registry_readonly(root_path)
    if not reg_ok:
        return _format_invalid_recovery_registry(_owner, reg_val, reg_rel, entity_id)

    live_epoch = int((reg_val or {}).get("epoch") or 0)
    revoked_txs = {str(x) for x in list((reg_val or {}).get("revoked") or []) if str(x).strip()}

    # 1. Collect active plan IDs, scope IDs, transaction IDs, and check committed plan/proof revocations.
    active_plan_ids: set[str] = set()
    active_scope_ids: set[str] = set()
    active_tx_ids: set[str] = set()
    proof_refs_to_check: list[str] = []
    blocked = _collect_active_recovery_bindings(_owner,
        root_path, gate_res, run_baseline, entity_id, live_epoch, active_plan_ids, active_scope_ids, active_tx_ids, proof_refs_to_check,
    )
    if blocked is not None:
        return blocked
    blocked = _verify_active_recovery_proof_refs(_owner, root_path, proof_refs_to_check, entity_id, live_epoch)
    if blocked is not None:
        return blocked
    blocked = _check_registry_revoked_items(_owner,
        revoked_txs, active_plan_ids, active_scope_ids, active_tx_ids, entity_id, reg_val, reg_rel, live_epoch,
    )
    if blocked is not None:
        return blocked

    # 2. Scan durable reopen/revocation records under logs/ci/b-route-reopen/** (always, even when run_dir=None).
    blocked = _reopen_durable_records._check_durable_reopen_records(_owner,
        root_path, entity_id, active_plan_ids, active_scope_ids, live_epoch,
    )
    if blocked is not None:
        return blocked

    # 3. Compare live epoch against run baseline's frozen recovery_epoch (or durable prior baseline when run_dir=None).
    blocked = _check_frozen_recovery_epoch(_owner, run_baseline, live_epoch, durable_signals, entity_id, reg_rel)
    if blocked is not None:
        return blocked

    return {
        "ok": True,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": "clean",
        "return_stage": None,
        "resume_ref": None,
        "live_epoch": live_epoch,
        "diagnostics": [],
    }
